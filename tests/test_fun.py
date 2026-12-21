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
    head = next(i for i in items if i.header == "Trophies")
    grid = next(i for i in items if i.grid)                              # (a grid of icons since 2026-12-10)
    cells = {c.title: c for c in grid.grid.values()}
    assert " of " in head.note and cells["Pocket change"].lit and not cells["A hundred gold"].lit
    assert "Not earned yet" in list(cells["A hundred gold"].tip.values())
    assert items[0].tiles and items[0].tiles[1].value.endswith(" of 25")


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
    assert ns.BountyText() == "Today's bounty: Earn 50s 00c out in the world (20s 00c of 50s 00c)"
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


def test_a_made_up_race_total_is_held_to_what_could_be_earned():
    # (2026-12-20, the security review's L5: "R1|999999999|60" from an edited copy won the race)
    L, ns = boot("""
      IsInGroup = function() return true end; IsInRaid = function() return false end
      C_ChatInfo = C_ChatInfo or {}
      C_ChatInfo.RegisterAddonMessagePrefix = function() end
      C_ChatInfo.SendAddonMessage = function() end""")
    L.execute("local ns = ...; ns.SessionEarned = function() return 3000000 end", ns)   # (you: 300g this session)
    ns.RaceReceive("Goldfang", "R1|999999999|60", "PARTY", "Liar-Realm")
    top = ns.RaceStandings()[1]
    assert top.you                                          # (a minute's play: about 200g at most, not 99,999g)
    liar = next(r for r in ns.RaceStandings().values() if r.who == "Liar")
    assert liar.earned <= 1000000 + 4000000 * 60 / 3600 + 1000000
    L.execute("MOCK.now = MOCK.now + 3600")
    ns.RaceReceive("Goldfang", "R1|999999999|3660", "PARTY", "Liar-Realm")
    liar = next(r for r in ns.RaceStandings().values() if r.who == "Liar")
    assert liar.earned <= 7000000                           # (an hour later: about 400g more at most)


def test_the_fun_bits_can_be_turned_off():
    L, ns = boot()
    rows = {r.title for r in ns.SettingsItems("fun").values() if r.title}   # (Fun and friends, 2026-12-10)
    assert {"Daily bounty", "Gold race in a party", "Trophies and jackpots", "Guild goals"} <= rows
    assert not rows & {r.title for r in ns.SettingsItems("money").values() if r.title}
    L.execute("GoldfangDB.settings.bounty = false")
    assert ns.BountyText() is None


def test_the_brag_card_and_the_tour():
    L, ns = boot()
    L.execute("local ns = ...; ns.session.fieldMoney = 25000; GoldfangDB.trophies = { pocket = { t = 1 } }", ns)
    s = ns.BragText()
    n = int(L.execute("local ns = ...; return #ns.TROPHIES", ns))
    assert s.startswith("My week with Goldfang: earned 2g 50s") and f"1 of {n} trophies" in s and s.endswith("goldfang.gg")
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
    rows = [r.title for r in ns.SettingsItems("fun").values() if r.title]
    assert "Leaderboard on goldfang.gg" in rows


def test_how_you_compare_from_the_companion():
    L, ns = boot()
    assert ns.CompareText() is None
    L.execute("""local ns = ...
      ns.data = ns.data or {}; ns.data.plan = ns.data.plan or {}
      ns.data.plan.compare = { [ns.PlayerName()] = { gph = 24000, earned = 96000, hours = 4, band = '30-49', pct = 71.6, players = 124 } }""", ns)
    s = ns.CompareText()[0]
    assert s == "2g 40s an hour out in the world this week: more than 72% of Goldfang players at level 30-49 (124 players)"
    # (on Trophies with the ranking since 2026-12-11, the cross-check: it was on Gold)
    titles = [x.title for x in ns.TrophyItems().values() if x.title]
    assert s in titles
    assert "How you compare" not in [x.header for x in ns.GoldItems().values() if x.header]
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
    assert not any("trophy:" in c for c in chat(L)) and any("trophies already" in c for c in chat(L))


def test_trophies_added_later_are_caught_up_quietly():
    # (0.29.59: a level 30 player who updates gets On the road and Halfway there without two cards)
    L, ns = boot("UnitLevel = function() return 30 end")
    L.execute("GoldfangDB.trophyIds = nil; GoldfangDB.trophies = {}; MOCK.chat = {}")
    ns.TrophyCheck()
    assert L.execute("return GoldfangDB.trophies.lvl30 ~= nil and GoldfangDB.trophies.lvl60 == nil")
    lines = chat(L)
    assert not any("trophy:" in c for c in lines) and any("trophies already" in c for c in lines)
    # the first trophies still say so (they'd been checked before)
    L.execute("MOCK.money = 150000; MOCK.chat = {}")
    ns.TrophyCheck()
    assert any("trophy: Pocket change" in c for c in chat(L))


def test_personal_bests_quiet_first_then_said_once_a_session():
    L, ns = boot()
    L.execute("""GoldfangDB.bests = nil; GoldfangDB.bestsSales = nil; MOCK.chat = {}
      GoldfangDB.outcomes = { { t = 100, r = 'sold', m = 50000 }, { t = 101, r = 'sold', m = 90000 } }""")
    ns.BestCheck()                                                       # (what you'd sold before: noted quietly)
    assert L.execute("return GoldfangDB.bests.sale.v") == 90000 and not any("personal best" in c for c in chat(L))
    L.execute("table.insert(GoldfangDB.outcomes, { t = time() + 5, r = 'sold', m = 120000 })")
    ns.BestCheck()
    assert any("personal best: biggest sale, 12g" in c and "(was 9g" in c for c in chat(L))
    assert L.execute("return GoldfangDB.trophies.best ~= nil")
    L.execute("MOCK.chat = {}; table.insert(GoldfangDB.outcomes, { t = time() + 9, r = 'sold', m = 150000 })")
    ns.BestCheck()
    assert L.execute("return GoldfangDB.bests.sale.v") == 150000 and not any("personal best" in c for c in chat(L))
    rows = list(ns.BestItems().values())
    assert rows[0].header == "Personal bests" and any(str(r.title).startswith("Biggest sale: 15g") for r in rows[1:])
    # a jackpot is a best too
    L.execute("local ns = ...; ns.BestOffer('jackpot', 30000)", ns)
    assert L.execute("return GoldfangDB.bests.jackpot.v") == 30000


def test_the_share_row_opens_the_week():
    L, ns = boot()
    items = list(ns.TrophyItems().values())
    share = next(i for i in items if i.title == "Share my week")
    assert share.title == "Share my week" and share.click == "Click: copy it"
    L.execute("local share = ...; share.onClick()", share)
    assert L.execute("return GoldfangCopyWindow:IsShown()")


def test_a_level_up_says_its_time_and_gold_and_counts_for_trophies():
    L, ns = boot("UnitLevel = function() return MOCK.lvl or 24 end")
    L.execute("""local ns = ...
      GoldfangDB.levelLog = nil; MOCK.chat = {}
      ns.LevelUp(24)                                                    -- (a whole level 24 from here)
      ns.LevelCoin(60000); ns.LevelCoin(50000)
      ns.LootEarned = function() return 5000 end
      ns.LevelTime = function(l) return l == 24 and 4320 or nil end
      MOCK.lvl = 25""", ns)
    done = ns.LevelUp(25)
    ns.LevelSay(done)
    lines = chat(L)
    assert any("level 24 done in 1 h 12 m: 11g 50s out in the world, no deaths." in c for c in lines), lines
    assert L.execute("return GoldfangDB.trophies.clean ~= nil and GoldfangDB.trophies.paidlevel ~= nil")
    # a death, and a level only seen part-way, isn't clean
    L.execute("local ns = ...; ns.LevelDied(); MOCK.chat = {}; MOCK.lvl = 26", ns)
    d = ns.LevelUp(26)
    assert int(L.execute("local d = ...; return d.deaths", d)) == 1
    L.execute("GoldfangDB.levelLog = {}; MOCK.chat = {}")
    part = ns.LevelUp(27)                                                # (seen part-way: no line, not clean)
    ns.LevelSay(part)
    assert part.whole is None and not any("done" in c for c in chat(L))


def test_ranked_row_and_news_at_login():
    L, ns = boot()
    # (no crowd yet: no ranked row, 2026-12-18, the owner: "hide social features")
    assert not any(str(x.title).startswith("Ranked") for x in ns.TrophyItems().values())
    L.execute("GoldfangDB.settings.socialAlways = true")                 # (asked for: shown as before)
    items = list(ns.TrophyItems().values())
    # (under the tiles, after today's bounty since 2026-12-11)
    ranked = next(x for x in items[1:3] if x.title == "Ranked seasons")
    assert ranked.click == "Click: the leaderboard setting"
    L.execute("""local ns = ...
      ns.data.plan = ns.data.plan or {}
      ns.data.plan.ranked = { [ns.PlayerName()] = { season = "Preseason", placement = 4, of = 5, matches = 4, wins = 3,
        last = { day = 100, delta = 0, pct = 0.7 } } }
      GoldfangDB.rankSeen = nil; MOCK.chat = {}""", ns)
    ns.RankedNews()                                                      # (the first look: nothing to say)
    assert not chat(L)
    assert str(ns.RankedRow().title) == "Ranked: placement 4 of 5"
    L.execute("""local ns = ...
      ns.data.plan.ranked[ns.PlayerName()] = { season = "Preseason", placement = 5, of = 5, matches = 5, wins = 4,
        fp = 1650, label = "Gold IV", lp = 50, last = { day = 101, delta = 0, pct = 0.8 } }""", ns)
    ns.RankedNews()
    assert any("ranked: placed in Gold IV" in c for c in chat(L))
    L.execute("""local ns = ...; MOCK.chat = {}
      ns.data.plan.ranked[ns.PlayerName()] = { season = "Preseason", placement = 5, of = 5, matches = 6, wins = 5,
        fp = 1722, label = "Gold III", lp = 22, last = { day = 102, delta = 22, pct = 0.9 } }""", ns)
    ns.RankedNews()
    assert any("ranked match: +22 Fang Points (Gold III, 22 pts)" in c for c in chat(L))
    row = ns.RankedRow()
    assert str(row.title) == "Ranked: Gold III, 22 pts" and "last +22" in str(row.sub)
    L.execute("MOCK.chat = {}")
    ns.RankedNews()                                                      # (the same match: once)
    assert not chat(L)


def test_merchant_career_counts_what_you_had_then_goes_up():
    L, ns = boot()
    L.execute("""local ns = ...
      GoldfangDB.career = nil
      GoldfangDB.outcomes = { { t = 50, r = 'sold', m = 600000 }, { t = 60, r = 'expired' } }
      ns.session.fieldMoney = 500000
      MOCK.chat = {}""", ns)
    while ns.CareerStep():                                               # (the loot log, a slice a frame)
        pass
    ns.CareerCheck()                                                     # (the session's 50g, the 60g sale: quietly)
    total = ns.CareerTotal()
    assert total >= 1100000 and not chat(L)
    row = ns.CareerRow()
    assert str(row.title) == "Merchant career: Hawker" and "to Trader" in str(row.sub) and str(row.pill).endswith("%")
    L.execute("table.insert(GoldfangDB.outcomes, { t = time() + 5, r = 'sold', m = 3500000 })")
    ns.CareerCheck()                                                     # (+350g: Trader)
    assert any("merchant career: you're a Trader now." in c for c in chat(L))
    assert ns.CareerTitle() == "Trader"
    L.execute("MOCK.chat = {}")
    ns.CareerCheck()                                                     # (each sale once)
    assert ns.CareerTotal() == total + 3500000 and not chat(L)
    # this session's coin counts as it comes in, once
    L.execute("local ns = ...; ns.session.fieldMoney = 520000", ns)
    ns.CareerCheck()
    assert ns.CareerTotal() == total + 3500000 + 20000


def test_party_titles_go_both_ways_and_only_known_shapes_show():
    L, ns = boot("""
      IsInGroup = function() return true end; IsInRaid = function() return false end
      MOCK.sent = {}
      C_ChatInfo = C_ChatInfo or {}; C_ChatInfo.SendAddonMessage = function(p, m, ch) table.insert(MOCK.sent, m) end
      UnitInParty = function(u) return u == 'party1' end
      UnitName = function(u) if u == 'party1' then return 'Bran' end return MOCK.name or 'Me' end""")
    ns.TitleSend(True)
    sent = [str(m) for m in L.execute("return MOCK.sent").values()]
    assert any(m.startswith("T1|Peddler|") or m.startswith("T1|") for m in sent)
    ns.TitleReceive("Goldfang", "T1|Broker|Mithril II", "PARTY", "Bran-Realm")
    ns.TitleReceive("Goldfang", "T1|Emperor|", "PARTY", "Odd")                    # (not a title Goldfang has)
    ns.TitleReceive("Goldfang", "T1|Trader|visit my shop", "PARTY", "Spam")       # (a rank in its own shape only)
    assert ns.PartyTitle("Bran").title == "Broker" and ns.PartyTitle("Bran").rank == "Mithril II"
    assert ns.PartyTitle("Odd") is None and ns.PartyTitle("Spam").rank is None
    lines = []
    tip = L.eval("{}")
    L.execute("""local tip, lines = ...
      tip.GetUnit = function() return 'Bran', 'party1' end
      tip.AddLine = function(self, s) table.insert(MOCK.tipLines, s) end
      MOCK.tipLines = {}""", tip, lines)
    ns.UnitTitleTooltip(tip)
    assert [str(s) for s in L.execute("return MOCK.tipLines").values()] == ["Goldfang: Broker · Mithril II"]
    # off: nothing sent, taken in or shown
    L.execute("GoldfangDB.settings.partyTitle = false; MOCK.sent = {}; MOCK.tipLines = {}")
    ns.TitleSend(True)
    ns.UnitTitleTooltip(tip)
    assert not list(L.execute("return MOCK.sent").values()) and not list(L.execute("return MOCK.tipLines").values())


def test_without_the_companion_the_tour_and_screens_say_where_to_get_it():
    # (2026-12-12: 76 CurseForge downloads, no new companion; the addon said where to get it nowhere a player could click)
    L, ns = boot()
    ns.Tour()
    assert L.execute("return GoldfangTour.count:GetText()") == "1 of 2"   # (two cards since 2026-12-15)
    L.execute("GoldfangTour.next._scripts.OnClick(GoldfangTour.next)")
    assert "Goldfang companion" not in str(L.execute("return GoldfangTour.text:GetText()"))   # (with it: not named)
    L.execute("local ns = ...; ns.data = nil", ns)
    ns.Tour()
    assert L.execute("return GoldfangTour.count:GetText()") == "1 of 2"
    L.execute("GoldfangTour.next._scripts.OnClick(GoldfangTour.next)")
    assert "The Goldfang companion, a small Windows app linked on Details > Today" in str(L.execute("return GoldfangTour.text:GetText()"))
    assert L.execute("return GoldfangTour.next.text") == "Done"
    rows = [r for r in ns.AddonOnlyToday(ns.PlayerName()).values() if r.title == "Get the Goldfang companion"]
    assert len(rows) == 1
    rows[0].onClick()
    assert L.execute("return GoldfangCopyWindow:IsShown()")
    assert L.execute("return GoldfangCopyWindow.box.edit:GetText()") == "https://goldfang.gg/download.html#companion"
    for key in ("route", "flips"):
        assert any(r.title == "Get the Goldfang companion" for r in ns.NeedsCompanion(key).values())
    assert any(r.title == "Get the Goldfang companion" for r in ns.AddonOnlyPlan(ns.PlayerName()).values())


def test_an_icon_the_game_lacks_falls_back_to_a_coin():
    # (2026-12-12 in game: the "Better than ever" trophy's INV_Misc_Trophy_03, a later expansion's, an empty square)
    L, ns = boot()
    L.execute("GetFileIDFromPath = function(p) if p:find('Missing') then return nil end return 1 end")
    assert ns.UI.Icon(r"Interface\Icons\INV_Misc_Missing_01") == r"Interface\Icons\INV_Misc_Coin_02"
    assert ns.UI.Icon(r"Interface\Icons\Ability_Warrior_BattleShout") == r"Interface\Icons\Ability_Warrior_BattleShout"
    assert ns.UI.Icon(r"Interface\AddOns\Goldfang\Assets\icon.png") == r"Interface\AddOns\Goldfang\Assets\icon.png"
    # no trophy is drawn with an icon from after Classic
    src = open("addon/Goldfang/Fun.lua", encoding="utf-8").read()
    assert "Trophy_0" not in src and "Achievement_" not in src


def test_the_companion_row_can_be_hidden_and_brought_back():
    # (2026-12-12, the owner: "is there a way to remove the row for someone that doesn't want it?")
    L, ns = boot()
    L.execute("local ns = ...; ns.data = nil", ns)
    me = ns.PlayerName()

    def row():
        return [r for r in ns.AddonOnlyToday(me).values() if r.title == "Get the Goldfang companion"]
    row()[0].onClick()
    assert L.execute("return GoldfangCopyWindow.extra:IsShown()")
    L.execute("GoldfangCopyWindow.extra._scripts.OnClick(GoldfangCopyWindow.extra)")     # Don't show this again
    assert not L.execute("return GoldfangCopyWindow:IsShown()")
    assert row() == [] and L.execute("return GoldfangDB.settings.companionPrompt") is False
    assert any("Some pages need the Goldfang companion" in str(r.text) for r in ns.NeedsCompanion("route").values())
    # Settings > Help brings it back
    t = [r for r in ns.SettingsItems("help", me).values() if r.title == "Where to get the companion"]
    assert len(t) == 1 and t[0].pill == "off"
    t[0].onClick()
    assert len(row()) == 1
    # another copy window (the brag card) has no such button
    ns.Brag()
    assert not L.execute("return GoldfangCopyWindow.extra:IsShown()")


def test_rankings_show_once_there_is_a_crowd():
    # 2026-12-18, the owner: "hide social features" until there's a crowd: this week's spread with CROWD_MIN players at
    # your level band, or another Goldfang player in your guild's goal or your party's race
    L, ns = boot()
    L.execute("""local ns = ...
      ns.data.plan = ns.data.plan or {}
      ns.data.plan.compare = { [ns.PlayerName()] = { gph = 50000, pct = 62, band = '20-29', players = 3 } }""", ns)
    assert not ns.SocialCrowd() and ns.CompareText() is None          # (three others: not a ranking yet)
    L.execute("local ns = ...; ns.data.plan.compare[ns.PlayerName()].players = 12", ns)
    assert ns.SocialCrowd() and "more than 62%" in ns.CompareText()[0]   # (the words, and the row)
