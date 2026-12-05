"""The craft check on recipe tooltips (2026-11-30, the owner: a crafting check on recipe tooltips): in the trade skill
and craft windows, what a recipe's mats cost, what the result sells for after the AH's cut (or a vendor's, if more) and
the difference; "Sell the mats instead" when the mats would fetch more; nothing when a price is missing."""
import pytest

from tests.test_addon_lua import load_addon
from tests.test_opportunities import strip

lupa = pytest.importorskip("lupa.lua51")

# the profession windows' calls and a tooltip with their Set* methods, as the client has them (before the addon loads,
# so its hooks go in). MOCK.recipes[index] = { link = , made = , mats = { { item, count }, ... } }
SETUP = r"""
MOCK.recipes = {}
GameTooltip = { lines = {} }
function GameTooltip:AddLine(s) table.insert(self.lines, s) end
function GameTooltip:Show() self.shown = true end
function GameTooltip:SetTradeSkillItem(index, reagent) self.lines = {} end
function GameTooltip:SetCraftItem(index, reagent) self.lines = {} end
function GameTooltip:SetCraftSpell(index) self.lines = {} end
function GameTooltip:SetRecipeResultItem(recipeID, reagents) self.lines = {} end
C_TradeSkillUI = { GetRecipeSchematic = function(id) return MOCK.schematics and MOCK.schematics[id] end }
local function rec(i) return MOCK.recipes[i] end
local function itemLink(id) return "|cffffffff|Hitem:" .. id .. "::::::::::::|h[Item " .. id .. "]|h|r" end
function GetTradeSkillNumReagents(i) return rec(i) and #rec(i).mats or 0 end
function GetTradeSkillReagentInfo(i, r) local m = rec(i).mats[r]; return "Mat " .. m[1], 134400, m[2], 0 end
function GetTradeSkillReagentItemLink(i, r) return itemLink(rec(i).mats[r][1]) end
function GetTradeSkillItemLink(i) local x = rec(i); return x.link or (x.item and itemLink(x.item)) end
function GetTradeSkillNumMade(i) return rec(i).made or 1, rec(i).made or 1 end
-- the craft window (Enchanting): no GetCraftNumMade, as Classic's
function GetCraftNumReagents(i) return rec(i) and #rec(i).mats or 0 end
function GetCraftReagentInfo(i, r) local m = rec(i).mats[r]; return "Mat " .. m[1], 134400, m[2], 0 end
function GetCraftReagentItemLink(i, r) return itemLink(rec(i).mats[r][1]) end
function GetCraftItemLink(i) local x = rec(i); return x.link or (x.item and itemLink(x.item)) end
issecretvalue = function(v) return MOCK.secret ~= nil and v == MOCK.secret end
"""

BAR, STONE, BRACERS, BOLT, VELLUM = 2840, 2835, 2853, 2996, 38682


def loaded():
    L, ns = load_addon(None, setup=SETUP, guide=False)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    # mats at 40s each; the bracers at 1g 94s 74c (1g 85s after the cut)
    L.eval("function(ns) ns.prices = { [2840] = '4000', [2835] = '4000', [2853] = '19474', [2996] = '10000' } end")(ns)
    return L, ns


def hover(L, method, index, reagent=None):
    L.execute(f"GameTooltip:{method}({index}{', ' + str(reagent) if reagent else ''})")
    return [strip(s) for s in L.eval("GameTooltip.lines").values()]


def test_a_profitable_recipe_says_what_it_makes():
    L, ns = loaded()
    L.execute("MOCK.recipes[3] = { item = 2853, mats = { { 2840, 2 }, { 2835, 1 } } }")
    assert hover(L, "SetTradeSkillItem", 3) == ["Goldfang: Mats ~1g 20s · sells ~1g 85s · +65s each"]
    assert L.eval("GameTooltip.shown") is True


def test_sell_the_mats_when_theyre_worth_more_than_the_result():
    L, ns = loaded()
    L.eval("function(ns) ns.prices[2853] = '10000' end")(ns)            # the bracers at 1g: 95s after the cut
    L.execute("MOCK.recipes[3] = { item = 2853, mats = { { 2840, 2 }, { 2835, 1 } } }")
    assert hover(L, "SetTradeSkillItem", 3) == [
        "Goldfang: Mats ~1g 20s · sells ~95s · -25s each",
        "  Sell the mats instead: they're worth more than the result"]


def test_a_vendor_price_counts_when_its_more_and_a_craft_making_several():
    L, ns = loaded()
    L.eval("function(ns) ns.data = { items = { [2853] = { v = 20000 } } } end")(ns)   # a vendor pays 2g
    L.execute("MOCK.recipes[3] = { item = 2853, mats = { { 2840, 2 }, { 2835, 1 } } }")
    assert hover(L, "SetTradeSkillItem", 3) == ["Goldfang: Mats ~1g 20s · sells ~2g · +80s each"]
    L.execute("MOCK.recipes[4] = { item = 2996, made = 2, mats = { { 2840, 3 } } }")    # 2 bolts at 95s each
    assert hover(L, "SetTradeSkillItem", 4) == ["Goldfang: Mats ~1g 20s · 2 sell for ~1g 90s · +70s a craft"]


def test_missing_prices_say_nothing():
    L, ns = loaded()
    L.execute("MOCK.recipes[5] = { item = 2853, mats = { { 2840, 2 }, { 9999, 1 } } }")   # a mat with no price
    assert hover(L, "SetTradeSkillItem", 5) == []
    L.execute("MOCK.recipes[6] = { item = 8888, mats = { { 2840, 2 } } }")                # a result with no price
    assert hover(L, "SetTradeSkillItem", 6) == []
    assert ns.CraftWords(BRACERS, 1, L.table()) is None                                     # no mats read


def test_the_craft_window_and_an_enchant():
    L, ns = loaded()
    L.execute("MOCK.recipes[1] = { link = '|cffffffff|Henchant:7418|h[Enchant Bracer - Minor Health]|h|r', "
              "mats = { { 2840, 1 } } }")
    assert hover(L, "SetCraftSpell", 1) == ["Goldfang: Mats ~40s (nothing to sell: it makes no item)"]
    L.execute("MOCK.recipes[2] = { item = 2853, mats = { { 2840, 2 }, { 2835, 1 } } }")
    assert hover(L, "SetCraftItem", 2) == ["Goldfang: Mats ~1g 20s · sells ~1g 85s · +65s each"]


def test_reagent_tooltips_the_setting_and_secret_values():
    L, ns = loaded()
    L.execute("MOCK.recipes[3] = { item = 2853, mats = { { 2840, 2 }, { 2835, 1 } } }")
    assert hover(L, "SetTradeSkillItem", 3, reagent=1) == []                # a reagent's own tooltip
    assert hover(L, "SetCraftItem", 3, reagent=2) == []
    L.eval("function(ns) ns.db.settings.tooltip = false end")(ns)
    assert hover(L, "SetTradeSkillItem", 3) == []
    L.eval("function(ns) ns.db.settings.tooltip = true end")(ns)
    L.execute("MOCK.secret = 2")                                               # a count the client keeps secret
    assert hover(L, "SetTradeSkillItem", 3) == []
    L.execute("MOCK.secret = nil")
    assert hover(L, "SetTradeSkillItem", 3) != []
    L.execute("GetTradeSkillReagentInfo = function() error('no') end")      # a call that fails: nothing, no error
    assert hover(L, "SetTradeSkillItem", 3) == []
    assert not list(L.eval("MOCK.reported").values())


def test_the_newer_profession_window():
    # 2026-11-30: GameTooltip:SetRecipeResultItem(recipeID, reagents, ...) and the recipe's schematic
    L, ns = loaded()
    L.execute("""MOCK.schematics = { [9001] = { outputItemID = 2853, quantityMin = 1, quantityMax = 1,
        reagentSlotSchematics = { { reagents = { { itemID = 2840 } }, quantityRequired = 2, reagentType = 1 },
                                  { reagents = { { itemID = 2835 } }, quantityRequired = 1, reagentType = 1 } } } }""")
    assert hover(L, "SetRecipeResultItem", "9001, {}") == ["Goldfang: Mats ~1g 20s · sells ~1g 85s · +65s each"]
    L.execute("MOCK.schematics[9002] = { outputItemID = 2853, reagentSlotSchematics = { { reagents = { { itemID = 2840 }, "
              "{ itemID = 2835 } }, quantityRequired = 2, reagentType = 1 } } }")   # (a choice of mats: can't tell)
    assert hover(L, "SetRecipeResultItem", "9002, {}") == []


def test_gf_check_says_which_profession_window_and_how_party_senders_look():
    # (2026-11-30, for the play test: which hooks went on and fired, and the race sender's shape, never its name)
    L, ns = loaded()
    detail = lambda what: next((c.detail for c in ns.SelfCheck().values() if c.what == what), None)
    assert "not used yet" in detail("Recipe tooltips") and "SetTradeSkillItem" in detail("Recipe tooltips")
    L.execute("MOCK.recipes[3] = { item = 2853, mats = { { 2840, 2 }, { 2835, 1 } } }")
    hover(L, "SetTradeSkillItem", 3)
    assert detail("Recipe tooltips").startswith("fired: trade")
    assert detail("Gold race") is None                                  # (no party messages yet)
    ns.RaceReceive("Goldfang", "R1|28500|3600", "PARTY", "Bran Stone-Realm")
    d = detail("Gold race")
    assert "1 party messages" in d and "realm: yes" in d and "space: yes" in d and "Bran" not in d
    assert detail("Game language")
