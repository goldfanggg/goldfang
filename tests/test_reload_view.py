"""2026-11-25 in game, the owner: "whenever I reload it reverts back to this view, I think it should hold the position
and view that it had when I logged off /reloaded": the windows come back as you left them."""
from tests.test_addon_lua import load_addon
from tests.test_guide import DATA, DB, SETUP, asked
from tests.test_opportunities import SETUP as OPP_SETUP
from wowgold import questdb as QD

DUMP = """local function dump(v)
  if type(v) == 'table' then
    local t = {}
    for k, x in pairs(v) do
      if type(x) ~= 'function' and type(x) ~= 'userdata' then
        t[#t + 1] = '[' .. (type(k) == 'string' and string.format('%q', k) or tostring(k)) .. ']=' .. dump(x)
      end
    end
    return '{' .. table.concat(t, ',') .. '}'
  end
  if type(v) == 'string' then return string.format('%q', v) end
  return tostring(v)
end
return dump(GoldfangDB)"""


def start(saved=None):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": "z400 a100 a102 c100 t102 t100 a101 c101 t101 z17 a103 t103"})
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    # (the Next box where it was last folded: in the game every frame has a place; the mock's have none)
    L.execute("local mt = getmetatable(CreateFrame('Frame')); mt.GetLeft = function() return 100 end; mt.GetTop = function() return 700 end")
    if saved:
        L.execute("GoldfangDB = " + saved)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def reload(L):
    return start(L.execute(DUMP))


def test_the_window_comes_back_where_it_was_on_its_page():
    # (2026-12-03, two layers: Details is the one window; Today and Plan are its pages)
    L, ns = start()
    ns.ExpandNext()
    ns.PlanTab("plan")
    # moved where you like it (the title bar's drag saves it so)
    L.execute("local d = GoldfangDB.settings.details; d.point, d.rel, d.x, d.y = 'TOPLEFT', 'BOTTOMLEFT', 640, 900")
    L2, ns2 = reload(L)
    assert L2.eval("GoldfangDetailsFrame and GoldfangDetailsFrame:IsShown()") and L2.eval("GoldfangTracker:IsShown()")
    assert ns2.DetailsIs("plan")
    p = L2.eval("{ GoldfangDetailsFrame:GetPoint(1) }")
    assert (p[1], p[3], p[4], p[5]) == ("TOPLEFT", "BOTTOMLEFT", 640, 900)


def test_closed_it_stays_closed():
    L, ns = start()
    ns.ExpandNext()
    ns.ShowDetails("quests")
    L.execute("GoldfangDetailsFrame.closeButton._scripts.OnClick(GoldfangDetailsFrame.closeButton)")   # (its x)
    L2, ns2 = reload(L)
    assert not L2.eval("GoldfangDetailsFrame and GoldfangDetailsFrame:IsShown()")
    assert L2.eval("GoldfangTracker:IsShown()")


def test_a_window_left_folded_stays_folded_even_with_the_old_open_at_login_on():
    """2026-11-25, the owner again: "the window still doesn't stay in the same state when logging in or reloading it
    swaps back" (their saved settings still had the old "Open at login" on, which overrode a folded window)."""
    L, ns = start()
    ns.ExpandNext()
    ns.FoldNext()
    L.execute("GoldfangDB.settings.showOnLogin = true")
    L2, ns2 = reload(L)
    assert not L2.eval("GoldfangDetailsFrame and GoldfangDetailsFrame:IsShown()")
    assert L2.eval("GoldfangDB.settings.showOnLogin") is None
