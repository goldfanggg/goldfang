"""/gf is Goldfang's short command only when no other addon has it (2026-12-21, the rival research: GatherForever
registers /gf too, and the chat box gives a shared command to whichever addon it reads last). With it taken, Goldfang
keeps /goldfang, says so once, and its chat lines name /goldfang."""
import pytest

pytest.importorskip("lupa")
from tests.test_addon_lua import load_addon   # noqa: E402
from tests.test_opportunities import DATA, SETUP   # noqa: E402


def login(other=""):
    L, ns = load_addon(DATA, setup=SETUP + other)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def chat(L):
    return [str(m) for m in L.execute("return MOCK.chat or {}").values()]


def test_with_no_other_owner_both_commands_are_goldfangs():
    L, ns = login()
    assert L.eval("SLASH_GOLDFANG1") == "/goldfang" and L.eval("SLASH_GOLDFANG2") == "/gf"
    assert not ns.gfTaken and ns.Slash() == "/gf"
    assert not any("another addon" in m for m in chat(L))


def test_another_addons_gf_is_left_alone_and_goldfang_says_goldfang():
    other = "SLASH_GATHERFOREVER1 = '/GF'; SlashCmdList.GATHERFOREVER = function() end"
    L, ns = login(other)
    assert L.eval("SLASH_GOLDFANG1") == "/goldfang" and L.eval("SLASH_GOLDFANG2") is None
    assert ns.gfTaken and ns.Slash() == "/goldfang"
    said = [m for m in chat(L) if "another addon" in m]
    assert len(said) == 1 and "/goldfang" in said[0]
    ns.Print("Set it with e.g. /gf reserve 50s or /gf bags.")
    last = chat(L)[-1]
    assert "/goldfang reserve 50s" in last and "/goldfang bags." in last and "/gf " not in last
    # (said once: the next login stays quiet)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    assert len([m for m in chat(L) if "another addon" in m]) == 1
