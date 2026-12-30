"""The guide box's Professions tab (ProfBox.lua, 2026-12-26). The owner: "blacksmithing will say to create copper bars, but
then when I swap to the smelting tab I can no longer see how many bars I need ... Or if I go to the bank I have to keep
opening the profession to see what's next"; "then under profession it would let you select which one you're focused on" """
from tests.test_addon_lua import load_addon
from tests.test_health import strip
from tests.test_opportunities import DATA, SETUP

PLAN = """function(ns)
  ns.data.names[2847] = "Copper Dagger"; ns.data.names[2840] = "Copper Bar"; ns.data.names[2770] = "Copper Ore"
  ns.LiveProfessions = function() return MOCK.profs end
  ns.InCombat = function() return MOCK.fight == true end
  ns.data.plan.profPlans = { [ns.PlayerName()] = { Blacksmithing = { from = 90, milestones = { { skill = 125, net = 0, steps = {
    { item = 2847, spell = 8880, n = 3, from = 90, to = 91, made = 1, learn = 0, reagents = { { item = 2840, qty = 6 } } } },
    mats = { { item = 2840, qty = 18, price = 199 } } } } } } }
end"""
ROWS = """local t = {}
  for _, b in ipairs(MOCK.frames) do
    if b._parent == GoldfangTracker.body and b._shown and b.title and b.top then t[#t + 1] = b end
  end
  table.sort(t, function(a, b) return a.top < b.top end)
  local out = {}
  for _, b in ipairs(t) do
    out[#out + 1] = b.title:GetText() or ""
    for _, c in ipairs(b.itemsOn and b.cells or {}) do if c._shown then out[#out + 1] = "  " .. c.item .. " x" .. c.qty end end
  end
  return out"""


def boot(profs="{ Blacksmithing = { rank = 90, max = 150 }, Mining = { rank = 90, max = 150 }, Cooking = { rank = 20, max = 75 } }"):
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute(f"MOCK.profs = {profs}; MOCK.money = 1000000; MOCK.counts[2840] = 100; MOCK.fire('ADDON_LOADED', 'Goldfang');"
              " MOCK.fire('PLAYER_LOGIN'); GoldfangDB.settings.craftShare = 1")
    L.eval(PLAN)(ns)
    ns.BoxProfsAgain()
    ns.RefreshTracker()
    return L, ns


def rows(L):
    return [strip(r) for r in L.execute(ROWS).values()]


def click(L, path):
    L.execute(f"local b = {path}; b._scripts.OnClick(b, 'LeftButton')")


def test_the_tab_shows_the_steps_and_you_pick_the_profession():
    L, ns = boot()
    assert L.eval("GoldfangTracker.rail:IsShown()") and L.eval("GoldfangTracker.tabProf:IsShown()")
    assert ns.BoxProf() is None                                                    # (as before until you pick it)
    click(L, "GoldfangTracker.tabProf")
    assert ns.BoxProf() == "Blacksmithing" and strip(L.eval("GoldfangTracker.head:GetText()")) == "Professions"
    assert strip(L.eval("GoldfangTracker.goalRow.left:GetText()")) == "Blacksmithing"
    assert strip(L.eval("GoldfangTracker.goalRow.right:GetText()")) == "90/150"
    assert any("Make Copper Dagger until 91 (about 3)" in r for r in rows(L)), rows(L)
    # the ones you craft with, Mining's bars being Blacksmithing's own steps; a click follows the other, on this character
    chips = [b.prof for b in L.eval("GoldfangTracker.chips.b").values()]
    assert chips == ["Blacksmithing", "Cooking"]
    click(L, "GoldfangTracker.chips.b[2]")
    assert ns.BoxProf() == "Cooking" and dict(L.eval("GoldfangDB.settings.boxProf"))[ns.CharKey()] == "Cooking"
    assert not any("Copper Dagger" in r for r in rows(L))
    click(L, "GoldfangTracker.tabGold")
    assert ns.BoxProf() is None and not L.eval("GoldfangTracker.chips:IsShown()")
    click(L, "GoldfangTracker.tabProf")
    assert ns.BoxProf() == "Cooking"                                               # (kept)


def test_the_steps_name_what_to_fetch_and_drop_off_as_you_do_them():
    L, ns = boot()
    ns.ShowProfTab("Blacksmithing")
    L.eval("""function(ns) MOCK.steps = { { header = "Next: 90 to 125" }, { quiet = true, text = "Do these in order." },
      { title = "1. Take from the bank", sub = "Copper Ore x20", take = true, groups = { { items = { { item = 2770, qty = 20 } } } } },
      { title = "2. Smelt", sub = "Copper Bar x20", groups = { { items = { { item = 2840, qty = 20 } } } } } }
      ns.CraftingStretchItems = function() return MOCK.steps end end""")(ns)
    L.execute("MOCK.gametime = (MOCK.gametime or 0) + 60")
    ns.RefreshTracker()
    r = rows(L)
    assert r[:4] == ["1. Take from the bank", "  2770 x20", "2. Smelt", "  2840 x20"], r
    assert not any("Do these in order" in x for x in r)
    # what you hold changes: the list's worked out again at the next draw, not KEEP seconds on
    L.execute("C_Timer.After = function() end; table.remove(MOCK.steps, 3); MOCK.fire('BAG_UPDATE_DELAYED')")
    ns.RefreshTracker()
    assert rows(L)[0] == "2. Smelt"


def test_it_stays_in_another_window_and_the_panel_steps_aside():
    L, ns = boot()
    L.eval("function(ns) C_TradeSkillUI = C_TradeSkillUI or {}; C_TradeSkillUI.GetBaseProfessionInfo = function() return MOCK.win end end")(ns)
    L.execute("MOCK.win = { professionName = 'Blacksmithing', skillLevel = 90, maxSkillLevel = 150 }; MOCK.fire('TRADE_SKILL_SHOW')")
    assert L.eval("GoldfangProfCoachFrame:IsShown()") is True                       # (the box on Leveling: the panel, as before)
    click(L, "GoldfangProfCoachFrame.keep")
    assert ns.BoxProf() == "Blacksmithing" and not L.eval("GoldfangProfCoachFrame:IsShown()")
    before = rows(L)
    L.execute("MOCK.fire('TRADE_SKILL_CLOSE'); MOCK.win = { professionName = 'Mining', skillLevel = 90, maxSkillLevel = 150 };"
              " MOCK.fire('TRADE_SKILL_SHOW')")
    ns.RefreshTracker()
    assert ns.BoxProf() == "Blacksmithing" and rows(L) == before                    # (smelting: the same steps, still there)
    L.execute("MOCK.fire('TRADE_SKILL_CLOSE')")
    ns.RefreshTracker()
    assert rows(L) == before


def test_a_fight_brings_leveling_back_and_no_profession_means_no_tab():
    L, ns = boot()
    ns.ShowProfTab("Blacksmithing")
    L.execute("MOCK.fight = true")
    ns.RefreshTracker()
    assert ns.BoxProf() is None and not L.eval("GoldfangTracker.tabProf.line:IsShown()")
    L.execute("MOCK.fight = false")
    ns.RefreshTracker()
    assert ns.BoxProf() == "Blacksmithing"
    L.execute("GoldfangDB.settings.trackerCollapsed = true")
    ns.RefreshTracker()
    assert ns.BoxProf() is None and not L.eval("GoldfangTracker.rail:IsShown()")
    # only gathering ones: nothing to craft, no tab, and the box as it was
    L, ns = boot("{ Mining = { rank = 90, max = 150 }, Skinning = { rank = 9, max = 75 } }")
    L.execute("GoldfangDB.settings.boxTab = 'prof'")
    ns.RefreshTracker()
    assert not L.eval("GoldfangTracker.tabProf:IsShown()") and ns.BoxProf() is None and rows(L)


def test_without_a_plan_it_says_what_to_do():
    L, ns = boot()
    L.eval("function(ns) ns.data.plan.profPlans = nil end")(ns)
    ns.ShowProfTab("Blacksmithing")
    assert ns.BoxProf() == "Blacksmithing" and rows(L)


def test_at_the_bank_the_step_moves_its_items():
    L, ns = boot()
    L.eval("""function(ns) MOCK.steps = { { title = "1. Take from the bank", sub = "Copper Ore x20", take = true,
        groups = { { items = { { item = 2770, qty = 20 } } } } } }
      ns.CraftingStretchItems = function() return MOCK.steps end
      ns.BankOpen = function() return MOCK.bank == true end
      ns.BankTake = function(items) MOCK.took = items[1].item .. " x" .. items[1].qty end end""")(ns)
    shown = """local t = {} for _, b in ipairs(MOCK.frames) do
      if b._parent == GoldfangTracker.body and b._shown and b.take and b.take._shown then t[#t + 1] = b.take end end return t"""
    ns.ShowProfTab("Blacksmithing")
    assert len(list(L.execute(shown).values())) == 0                                # (away from the bank: no button)
    L.execute("MOCK.bank = true")
    ns.RefreshTracker()
    b = list(L.execute(shown).values())
    assert len(b) == 1 and strip(b[0].label.GetText(b[0].label)) == "Take out"
    b[0]._scripts.OnClick(b[0], "LeftButton")
    assert L.eval("MOCK.took") == "2770 x20"
