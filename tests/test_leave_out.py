"""The guide acts on what it learns (2026-11-22, the owner): a quest skipped twice: "Ask me in game" (leave it out from
now on, on all your characters?); a step you get stuck on: "Lower its priority" (the stall time as its minutes)."""
from tests.test_guide import boot, current


def chat(L):
    return "\n".join(L.eval("MOCK.chat").values())


def test_a_quest_skipped_twice_is_asked_about_and_yes_leaves_it_out_everywhere():
    L, ns = boot()
    assert current(ns)[0][0] == "Accept Pacify the Centaur"
    ns.GuideSkip()                                                       # once: nothing asked
    assert ns.GuideLeaveAsk() is None
    ns.GuideUnskip()
    ns.GuideSkip()                                                       # twice (here, or once on an alt)
    ask = ns.GuideLeaveAsk()
    assert ask.q == 100 and ask.skips == 2 and ask.name == "Pacify the Centaur"
    assert "skipped Pacify the Centaur 2 times. Leave it out from now on" in chat(L)
    # asked in the Next box (Yes / No) and on Today when the box is open as the window
    assert any("Leave Pacify the Centaur out" in (r.title or "") for r in ns.GuideTodayRows().values())
    assert any("Leave Pacify the Centaur out" in (r.title or "") for r in ns.GuideItems().values())
    ns.RefreshTracker()
    # yes: gone on every character, even after bringing your own skips back
    assert ns.GuideLeaveOut(True)
    assert ns.GuideLeaveAsk() is None and not ns.GuideHas(100)
    ns.GuideResetSkips()
    assert all("Pacify" not in t for t, _ in current(ns))
    L.execute("UnitName = function() return 'Lira', 'Ember' end")      # an alt: its own skips, none
    assert ns.PlayerName() != 'Tarn Ember'
    ns.GuideInvalidate()
    assert all("Pacify" not in t for t, _ in current(ns))
    # Details > Guide lists it; a click brings it back (and it isn't asked about again)
    rows = list(ns.GuideItems().values())
    assert any((r.header or "").startswith("Left out on all your characters") for r in rows)
    back = [r for r in rows if r.pill == "left out"][0]
    back.onClick()
    assert ns.GuideHas(100)
    ns.GuideSkip(); ns.GuideUnskip(); ns.GuideSkip()
    assert ns.GuideLeaveAsk() is None


def test_no_keeps_it_and_is_not_asked_again():
    L, ns = boot()
    ns.GuideSkip(); ns.GuideUnskip(); ns.GuideSkip()
    SlashCmdList = L.globals().SlashCmdList
    SlashCmdList.GOLDFANG("leaveout no")
    assert ns.GuideLeaveAsk() is None and "keeping Pacify the Centaur" in chat(L)
    ns.GuideUnskip()
    assert current(ns)[0][0] == "Accept Pacify the Centaur"
    ns.GuideSkip()
    assert ns.GuideLeaveAsk() is None
    SlashCmdList.GOLDFANG("leaveout yes")
    assert "nothing to answer" in chat(L)


def test_learning_off_still_asks():
    # (2026-11-22 review: the question counted Learn.lua's skips, which stop with learning off, so it was never asked;
    # the guide counts skips itself now, and Learn.lua's still aren't written)
    L, ns = boot()
    L.execute("GoldfangDB.settings.learn = false")
    ns.GuideSkip(); ns.GuideUnskip(); ns.GuideSkip()
    ask = ns.GuideLeaveAsk()
    assert ask.q == 100 and ask.skips == 2
    assert L.eval("GoldfangDB.learn and GoldfangDB.learn.skip and GoldfangDB.learn.skip[100]") is None


def test_a_step_you_stall_on_counts_as_slower_never_faster():
    L, ns = boot()
    est = ns.Quest(100).mins
    L.execute("GoldfangDB.learn = GoldfangDB.learn or {}; ns_ = nil")
    ns.LearnStore()
    L.execute("GoldfangDB.learn.stuck[100] = 45")
    assert ns.Quest(100).mins == max(45, est or 0)
    L.execute("GoldfangDB.learn.qmin[100] = '60,62,58'")                 # your own time (held to 4x the estimate)
    # (held to a quarter..4x when there's an estimate; with none, yours: the test DB's estimate depends on which tests
    # ran first, so the expectation follows it)
    own = min(max(60, est * 0.25), est * 4) if est and est > 0 else 60
    assert ns.Quest(100).mins == max(own, 45)
    L.execute("GoldfangDB.learn.stuck[100] = 12")                        # a short stall doesn't make it faster
    assert ns.Quest(100).mins == max(own, 12)
    L.execute("GoldfangDB.learn.stuck[100] = 900")                       # left first all evening: counted to 4 hours
    assert ns.Quest(100).mins == 240
    assert ns.QuestMinutes(999, None) is None
