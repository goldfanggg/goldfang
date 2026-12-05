"""What counts as earned out in the world (2026-11-30, the owner: "make sure we're not counting any gold that's earn't
through trades or random mail from non alt chars"; "I want to avoid goldbuyers leading the board"): quest rewards and
looted coin only; money while a mailbox, AH, bank or trade window is open, or just after one closes, is trading."""
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP


def boot():
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.money = 10000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def test_mail_and_trades_never_count_as_earned():
    L, ns = boot()
    trade = L.execute("return Enum.PlayerInteractionType.TradePartner")
    mail = L.execute("return Enum.PlayerInteractionType.MailInfo")
    L.execute(f"""MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', {mail})
      MOCK.money = 1010000; MOCK.fire('PLAYER_MONEY')                       -- 100g from the mailbox
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', {mail})
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', {trade})
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_HIDE', {trade})
      MOCK.gametime = MOCK.gametime + 1
      MOCK.money = 2010000; MOCK.fire('PLAYER_MONEY')                       -- 100g landing just after a trade closed""")
    s = L.execute("local ns = ...; return ns.session", ns)
    assert (s.fieldMoney or 0) == 0 and s.marketMoney == 2000000
    L.execute("""MOCK.gametime = MOCK.gametime + 60
      MOCK.money = 2010500; MOCK.fire('PLAYER_MONEY')""")                   # 5s looted a minute later: earned
    assert L.execute("local ns = ...; return ns.session.fieldMoney", ns) == 500
