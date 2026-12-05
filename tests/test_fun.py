"""The fun bits (Fun.lua, 2026-11-30, the owner: "I was thinking of trying to add something fun"; picked "1, 2, 3, 4"):
the gold race with your party, trophies, the jackpot and the daily bounty."""
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP


def boot(extra=""):
    L, ns = load_addon(DATA, setup=SETUP + extra)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    L.execute("GoldfangDB.trophies = GoldfangDB.trophies or {}; GoldfangDB.trophiesSeeded = true")   # (past the first check's quiet catch-up)
    return L, ns


def chat(L):
    return [str(c) for c in L.execute("return MOCK.chat").values()]


def test_trophies_are_earned_once_and_listed():
    L, ns = boot()
    L.execute("GoldfangDB.trophies = nil; GoldfangDB.trophiesSeeded = nil; MOCK.money = 5000; MOCK.chat = {}")
    ns.TrophyCheck()                                                     # (the first check: what you had, quietly)
    L.execute("MOCK.money = 150000; MOCK.chat = {}")                    # 15g: Pocket change
    ns.TrophyCheck()
    assert any("trophy: Pocket change" in c for c in chat(L))
    assert L.execute("return GoldfangDB.trophies.pocket ~= nil and GoldfangDB.trophies.hundred == nil")
    L.execute("MOCK.chat = {}")
    ns.TrophyCheck()
    assert not any("trophy:" in c for c in chat(L))                      # (once)
    items = list(ns.TrophyItems().values())
    assert items[0].note.startswith("1 of ") and any(i.title == "Pocket change" and i.pill == "earned" for i in items)


def test_a_valuable_loot_is_a_jackpot_once():
    L, ns = boot()
    L.execute("""local ns = ...
      ns.VendorPrice = function(id) return id == 4500 and 30000 or 0 end
      MOCK.chat = {}""", ns)
    ns.OnLooted(L.eval("{ [4500] = 1 }"))
    lines = chat(L)
    assert any(c.startswith("|cffd9aa45Goldfang|r: Jackpot!") or "Jackpot!" in c for c in lines)
    assert any("trophy: Jackpot" in c for c in lines)
    L.execute("MOCK.chat = {}")
    ns.OnLooted(L.eval("{ [4500] = 1 }"))
    assert not any("Jackpot!" in c for c in chat(L))                     # (once a session an item)


def test_the_daily_bounty_counts_up_and_keeps_a_streak():
    L, ns = boot()
    L.execute("""local ns = ...
      ns.BagsForAH = function() return {}, 0 end                         -- (nothing for the AH: post doesn't fit)
      GoldfangDB.outcomes = {}""", ns)
    b = ns.Bounty()
    assert b.kind in ("earn", "gather")
    L.execute("""local ns = ...
      GoldfangDB.bounty[ns.CharKey()].kind = 'earn'
      GoldfangDB.bounty[ns.CharKey()].target = 5000
      ns.session.fieldMoney = 2000""", ns)
    assert ns.BountyText() == "Today's bounty: Earn 50s 00c in coin out in the world (20s 00c of 50s 00c)"
    L.execute("local ns = ...; ns.session.fieldMoney = 6000; MOCK.chat = {}", ns)
    ns.BountyCheck()
    assert any("bounty done: Earn 50s" in c for c in chat(L)) and any("trophy: Bounty hunter" in c for c in chat(L))
    assert L.execute("local ns = ...; return GoldfangDB.bounty[ns.CharKey()].streak", ns) == 1
    # the next day: a new one, and finishing it keeps the streak going
    L.execute("""local ns = ...
      MOCK.now = MOCK.now + 86400
      ns.session.fieldMoney = 0""", ns)
    b = ns.Bounty()
    assert not b.done and int(b.streak) == 1
    L.execute("""local ns = ...
      local b = GoldfangDB.bounty[ns.CharKey()]
      b.kind, b.target = 'earn', 100
      ns.session.start = MOCK.now; ns.session.fieldMoney = 500""", ns)
    ns.BountyCheck()
    assert L.execute("local ns = ...; return GoldfangDB.bounty[ns.CharKey()].streak", ns) == 2


def test_the_gold_race_shows_who_is_ahead_and_who_won():
    L, ns = boot("""
      IsInGroup = function() return true end; IsInRaid = function() return false end
      MOCK.sent = {}
      C_ChatInfo = C_ChatInfo or {}
      C_ChatInfo.RegisterAddonMessagePrefix = function() end
      C_ChatInfo.SendAddonMessage = function(prefix, msg, chan) table.insert(MOCK.sent, prefix .. ' ' .. msg .. ' ' .. chan) end""")
    L.execute("local ns = ...; ns.SessionEarned = function() return 33000 end", ns)
    ns.RaceSend(True)
    assert L.execute("return MOCK.sent[1]").startswith("Goldfang R1|33000|")
    ns.RaceReceive("Goldfang", "R1|28500|3600", "PARTY", "Bran-Realm")
    ns.RaceReceive("Goldfang", "R1|99999|3600", "WHISPER", "Liar-Realm")   # (the party's channel only)
    line, tip = ns.RaceLine()
    assert "You +3g 30s" in line and "Bran +2g 85s" in line and "Liar" not in line
    assert line.index("You") < line.index("Bran")                       # (the leader first)
    # the party breaks up after ten minutes of racing: who won
    L.execute("MOCK.now = MOCK.now + 700; MOCK.chat = {}")
    ns.RaceReceive("Goldfang", "R1|28600|4300", "PARTY", "Bran-Realm")
    ns.RaceOver()
    assert any("gold race over: you won with +3g 30s (Bran +2g 86s)" in c for c in chat(L))
    assert any("trophy: Gold rush" in c for c in chat(L))


def test_the_fun_bits_can_be_turned_off():
    L, ns = boot()
    rows = {r.title for r in ns.SettingsItems("money").values() if r.title}
    assert {"Daily bounty", "Gold race in a party"} <= rows
    assert "Trophies and jackpots" in {r.title for r in ns.SettingsItems("display").values() if r.title}
    L.execute("GoldfangDB.settings.bounty = false")
    assert ns.BountyText() is None


def test_the_brag_card_and_the_tour():
    L, ns = boot()
    L.execute("local ns = ...; ns.session.fieldMoney = 25000; GoldfangDB.trophies = { pocket = { t = 1 } }", ns)
    s = ns.BragText()
    assert s.startswith("My week with Goldfang: earned 2g 50s") and "1 of 14 trophies" in s and s.endswith("goldfang.gg")
    ns.Brag()
    assert L.execute("return GoldfangCopyWindow:IsShown()")
    ns.Tour()
    assert L.execute("return GoldfangTour:IsShown()")
    for _ in range(4):
        L.execute("GoldfangTour.next._scripts.OnClick(GoldfangTour.next)")
    assert not L.execute("return GoldfangTour:IsShown()") and L.execute("return GoldfangDB.tourDone") is True


def test_leaderboard_names_are_checked_and_opt_in_is_per_character():
    L, ns = boot()
    assert ns.BoardNameProblem("Tarn") is None and ns.BoardNameProblem("Bank Ember") is None
    for bad in ("ab", "x" * 17, "www goldshop", "Cheap Gold Fast", "buyg0ld", "Name12345", "two  spaces", "9lives",
                "visit discord", "Hi!"):
        assert ns.BoardNameProblem(bad), bad
    assert ns.Board() is None
    L.execute("MOCK.chat = {}")
    L.execute("SlashCmdList.GOLDFANG('board on')")
    assert L.execute("local ns = ...; return GoldfangDB.board[ns.CharKey()].on", ns) is True
    assert any("Pick a name" in c for c in chat(L))
    L.execute("SlashCmdList.GOLDFANG('board name www.gold.com')")
    assert ns.Board().name is None
    L.execute("SlashCmdList.GOLDFANG('board name Tarn the Bold')")
    assert ns.Board().name == "Tarn the Bold" and any("once it's been reviewed" in c for c in chat(L))
    L.execute("SlashCmdList.GOLDFANG('board off')")
    assert ns.Board().on is False and ns.Board().name == "Tarn the Bold"
    rows = [r.title for r in ns.SettingsItems("money").values() if r.title]
    assert "Leaderboard on goldfang.gg" in rows


def test_how_you_compare_from_the_companion():
    L, ns = boot()
    assert ns.CompareText() is None
    L.execute("""local ns = ...
      ns.data = ns.data or {}; ns.data.plan = ns.data.plan or {}
      ns.data.plan.compare = { [ns.PlayerName()] = { gph = 24000, earned = 96000, hours = 4, band = '30-49', pct = 71.6, players = 124 } }""", ns)
    s = ns.CompareText()[0]
    assert s == "2g 40s an hour out in the world this week: more than 72% of Goldfang players at level 30-49 (124 players)"
    heads = [x.header for x in ns.GoldItems().values() if x.header]
    assert "How you compare" in heads
    assert "ahead of 72% of players at my level" in ns.BragText()


def test_the_review_fixes():
    # 2026-11-30, the review of the fun bits
    L, ns = boot("""
      IsInGroup = function() return true end; IsInRaid = function() return false end
      C_ChatInfo = C_ChatInfo or {}; C_ChatInfo.SendAddonMessage = function() end""")
    # your own race message back (Forever's names have surnames): not a racer
    me = ns.PlayerName().split(" ")[0]
    ns.RaceReceive("Goldfang", "R1|100|60", "PARTY", ns.PlayerName() + "-Realm")
    assert ns.RaceLine() is None
    # the tour's last card says Done
    ns.Tour()
    for _ in range(3):
        L.execute("GoldfangTour.next._scripts.OnClick(GoldfangTour.next)")
    assert L.execute("return GoldfangTour.next.text") == "Done"
    # a broken streak shows 0 on the new day
    L.execute("""local ns = ...
      GoldfangDB.bounty = { [ns.CharKey()] = { day = '2001-01-01', kind = 'earn', target = 1, done = true, streak = 5,
        last = '2001-01-01' } }""", ns)
    assert int(ns.Bounty().streak) == 0
    # opening Trophies before the first check doesn't make the first check loud
    L.execute("GoldfangDB.trophies = nil; GoldfangDB.trophiesSeeded = nil; MOCK.money = 150000; MOCK.chat = {}")
    ns.TrophyItems()
    ns.TrophyCheck()
    assert not any("trophy:" in c for c in chat(L)) and any("earned 1 trophies already" in c for c in chat(L))
