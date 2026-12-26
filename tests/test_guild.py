"""Guild goals (2026-12-10, docs/fun-design.md): one goal a week for a guild, the same in every member's game; each
sends its part over the guild's addon messages and adds up everyone's."""
from tests.test_fun import boot, chat

GUILD = """
  IsInGuild = function() return true end
  GetGuildInfo = function() return 'Tusk and Tide' end
  MOCK.sent = {}
  C_ChatInfo = C_ChatInfo or {}; C_ChatInfo.SendAddonMessage = function(p, m, ch) table.insert(MOCK.sent, ch .. ' ' .. m) end"""


def test_the_goal_is_the_same_for_a_guild_and_week_and_changes_week_to_week():
    L, ns = boot(GUILD)
    a, b = ns.GuildGoal("Tusk and Tide", 3), ns.GuildGoal("Tusk and Tide", 3)
    assert a.kind == b.kind and a.kind in ("earn", "gather", "sell")
    kinds = {ns.GuildGoal("Tusk and Tide", w).kind for w in range(6)}
    assert len(kinds) == 3
    L.execute("IsInGuild = function() return false end")
    assert ns.GuildGoal() is None and ns.GuildRow() is None


def test_parts_are_sent_added_up_and_done_once():
    L, ns = boot(GUILD)
    g = ns.GuildGoal()
    L.execute("""local ns = ...
      GoldfangDB.outcomes = {}; GoldfangDB.gathered = {}
      for i = 1, 30 do table.insert(GoldfangDB.outcomes, { t = time(), r = 'sold', m = 100 }) end
      for i = 1, 200 do table.insert(GoldfangDB.gathered, { t = time(), item = 2447, qty = 1 }) end
      ns.session.fieldMoney = 900000""", ns)
    ns.GuildSend(True)
    sent = [str(m) for m in L.execute("return MOCK.sent").values()]
    assert sent and sent[0].startswith(f"GUILD W1|{int(g.week)}|{g.kind}|")
    assert ns.GuildRow() is None                     # (alone: no goal shown, 2026-12-18, "hide social features")
    L.execute("GoldfangDB.settings.socialAlways = true")
    assert "second guild member" in str(ns.GuildRow().sub)                    # (asked for: shown, and why it waits)
    L.execute("GoldfangDB.settings.socialAlways = nil")
    big = {"earn": 2000000, "gather": 300, "sell": 100}[g.kind]
    ns.GuildReceive("Goldfang", f"W1|{int(g.week)}|{g.kind}|{big}", "GUILD", "Bran-Realm")
    ns.GuildReceive("Goldfang", f"W1|{int(g.week) - 1}|{g.kind}|{big}", "GUILD", "Old")        # (last week's)
    ns.GuildReceive("Goldfang", f"W1|{int(g.week)}|{g.kind}|{big}", "PARTY", "Party")           # (not the guild's)
    p = ns.GuildProgress()
    share = {"earn": 400000, "gather": 60, "sell": 15}[g.kind]
    assert p.members == 2 and p.total >= 2 * share and p.total - p.mine == 2 * share   # (a member's part: 2 shares at most)
    L.execute("MOCK.chat = {}")
    ns.GuildCheck()
    assert any("guild goal done:" in c for c in chat(L))
    L.execute("MOCK.chat = {}")
    ns.GuildCheck()
    assert not chat(L)                                                        # (once a week)
    assert "%" in str(ns.GuildRow().pill)


def test_off_sends_and_takes_nothing():
    L, ns = boot(GUILD + "\n  GoldfangDB = GoldfangDB or {}")
    L.execute("GoldfangDB.settings.guildGoals = false; MOCK.sent = {}")
    ns.GuildSend(True)
    g = ns.GuildGoal()
    ns.GuildReceive("Goldfang", f"W1|{int(g.week)}|{g.kind}|5", "GUILD", "Bran")
    assert not list(L.execute("return MOCK.sent").values()) and ns.GuildRow() is None


def test_parts_heard_last_week_or_in_another_guild_dont_count():
    L, ns = boot(GUILD)
    g = ns.GuildGoal()
    ns.GuildReceive("Goldfang", f"W1|{int(g.week)}|{g.kind}|5", "GUILD", "Bran")
    assert ns.GuildProgress().members == 2
    L.execute("GetGuildInfo = function() return 'Another Guild' end")
    assert ns.GuildProgress().members == 1
    L.execute("GetGuildInfo = function() return 'Tusk and Tide' end")
    ns.GuildReceive("Goldfang", f"W1|{int(g.week)}|{g.kind}|5", "GUILD", "Bran")
    L.execute("MOCK.now = MOCK.now + 7 * 86400")           # (the week turns while you play: last week's part isn't this goal's)
    assert ns.GuildProgress().members == 1


def test_old_done_marks_go_at_login():
    L, ns = boot(GUILD)
    w = ns.GuildWeek()
    db = L.eval(f"{{ guildDone = {{ [{w}] = true, [{w - 1}] = true, [{w - 9}] = true }} }}")
    ns.PruneGuild(db)
    assert set(db.guildDone.keys()) == {w, w - 1}
