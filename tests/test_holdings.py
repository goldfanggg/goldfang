"""What each character holds and can craft, in item tooltips (2026-12-21, the rival research's build list #5): bags
noted as they change, the bank when it's open, the recipes you know matched to what they make; your own ruleset's
characters only."""
import pytest

pytest.importorskip("lupa")
from tests.test_addon_lua import load_addon   # noqa: E402
from tests.test_opportunities import DATA, SETUP   # noqa: E402


def login():
    L, ns = load_addon(DATA, setup=SETUP + """
      C_TradeSkillUI = C_TradeSkillUI or {}
      C_TradeSkillUI.GetRecipeSchematic = function(id) if id == 2660 then return { outputItemID = 2862 } end return {} end""")
    L.execute("MOCK.counts[2840] = 12; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def lines(ns, item):
    got = ns.HeldLines(item)
    return {l[1]: str(l[2]) for l in got.values()} if got else {}


def test_your_bags_alone_say_nothing_an_alts_bank_and_yours_add_up():
    L, ns = login()
    assert lines(ns, 2840) == {}   # (only your own bags: you can see them)
    L.execute("GoldfangDB.held['Bank Ember - Testrealm'] = { bank = { [2840] = 40 }, bags = {} }; GoldfangDB.chars['Bank Ember - Testrealm'] = { t = 1 }")
    L.execute("MOCK.fire('BAG_UPDATE_DELAYED')"); ns.LaterNow()   # (any change: read again)
    got = lines(ns, 2840)
    assert got["You have"].startswith("52: ") and "Bank Ember 40 (bank)" in got["You have"] and "you 12" in got["You have"]


def test_another_rulesets_character_isnt_counted():
    L, ns = login()
    L.execute("GoldfangDB.held['Oro Ember - Testrealm'] = { bags = { [2840] = 5 } };"
              " GoldfangDB.chars['Oro Ember - Testrealm'] = { t = 1, ruleset = 'Hardcore' }; MOCK.fire('BAG_UPDATE_DELAYED')"); ns.LaterNow()
    assert lines(ns, 2840) == {}


def test_who_can_craft_it():
    L, ns = login()
    me = ns.CharKey()
    L.execute(f"GoldfangDB.known = {{ ['{me}'] = {{ [2660] = true }}, ['Lira Ember - Testrealm'] = {{ [2660] = true }} }}")
    L.execute("MOCK.fire('TRADE_SKILL_SHOW')"); ns.LaterNow()
    assert L.eval("GoldfangDB.recipeOut[2660]") == 2862
    assert lines(ns, 2862)["Can craft"] == "you, Lira Ember"
    # the tooltip shows them
    tl = ns.TooltipLines(2862)
    assert any(str(l[1]) == "Can craft" for l in tl.values())


# ---- the 2026-12-21 review of 0.29.122: Forever's bank is tabs (Enum.BagIndex.CharacterBankTab_1 up), not bank bags
BANK = """
Enum.BagIndex = { ReagentBag = 5, CharacterBankTab_1 = 6, CharacterBankTab_2 = 7, CharacterBankTab_3 = 8,
  CharacterBankTab_4 = 9, CharacterBankTab_5 = 10, CharacterBankTab_6 = 11 }
MOCK.bags = { [5] = { { 2589, 3 } }, [6] = { { 2840, 40 } }, [11] = { { 2841, 7 } } }
local slots, info = C_Container.GetContainerNumSlots, C_Container.GetContainerItemInfo
C_Container.GetContainerNumSlots = function(b) if MOCK.bags[b] then return 98 end return slots(b) end
C_Container.GetContainerItemInfo = function(b, s)
  local t = MOCK.bags[b]
  if t then return t[s] and { itemID = t[s][1], stackCount = t[s][2] } or nil end
  return info(b, s)
end
"""


def test_the_bank_tabs_are_read_and_the_reagent_bag_is_a_bag():
    L, ns = login()
    L.execute(BANK + "MOCK.fire('BANKFRAME_OPENED'); MOCK.fire('BAG_UPDATE_DELAYED')")
    h = L.eval("GoldfangDB.held")[ns.CharKey()]
    assert dict(h.bank) == {2840: 40, 2841: 7}
    assert dict(h.bags)[2589] == 3


def test_soulbound_ones_are_noted_apart():
    L, ns = login()
    L.execute(BANK + """
      local game = C_Container.GetContainerItemInfo
      C_Container.GetContainerItemInfo = function(b, s)
        local i = game(b, s)
        if i then i.isBound = i.itemID == 2841 end
        return i
      end
      MOCK.fire('BANKFRAME_OPENED'); MOCK.fire('BAG_UPDATE_DELAYED')""")
    h = L.eval("GoldfangDB.held")[ns.CharKey()]
    assert dict(h.bank) == {2840: 40, 2841: 7} and dict(h.bankBound) == {2841: 7} and dict(h.bagsBound) == {}


def test_moving_an_item_to_the_bank_and_closing_it_keeps_the_bank():
    L, ns = login()
    L.execute(BANK + "MOCK.fire('BANKFRAME_OPENED'); MOCK.bags[7] = { { 2842, 5 } }; MOCK.fire('BAG_UPDATE_DELAYED')")
    # (closed: the game gives nothing for the bank any more)
    L.execute("MOCK.bags = {}; MOCK.fire('BANKFRAME_CLOSED'); MOCK.fire('BANKFRAME_CLOSED')")
    assert dict(L.eval("GoldfangDB.held")[ns.CharKey()].bank) == {2840: 40, 2841: 7, 2842: 5}


def test_a_recipe_the_game_hasnt_loaded_is_asked_again():
    L, ns = login()
    me = ns.CharKey()
    L.execute(f"GoldfangDB.known = {{ ['{me}'] = {{ [2660] = true }} }}; MOCK.schem = C_TradeSkillUI.GetRecipeSchematic;"
              " C_TradeSkillUI.GetRecipeSchematic = function() return nil end")
    ns.NoteRecipeOutputs()
    L.execute("C_TradeSkillUI.GetRecipeSchematic = MOCK.schem")
    ns.NoteRecipeOutputs()
    assert L.eval("GoldfangDB.recipeOut[2660]") == 2862


def test_a_forgotten_characters_bags_arent_counted():
    L, ns = login()
    L.execute("GoldfangDB.held['Bank Ember - Testrealm'] = { bank = { [2840] = 40 }, bags = {} }; GoldfangDB.chars['Bank Ember - Testrealm'] = { t = 1 };"
              " MOCK.fire('BAG_UPDATE_DELAYED')"); ns.LaterNow()
    assert "Bank Ember" in lines(ns, 2840)["You have"]
    ns.SetGone("Bank Ember", True)
    assert lines(ns, 2840) == {}
