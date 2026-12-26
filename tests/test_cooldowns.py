"""Money cooldowns across characters (2026-12-21, the rival research's build list #3): each character notes when its
transmutes, Mooncloth and Salt Shaker are ready from the game's own cooldown; Details > Characters lists every
character's, Today has a line when one is ready, and the chat says each ready one once."""
import pytest

pytest.importorskip("lupa")
from tests.test_addon_lua import load_addon   # noqa: E402
from tests.test_opportunities import DATA, SETUP   # noqa: E402
from tests.test_slash_clash import chat   # noqa: E402

SPELLS = """
MOCK.known = { [17187] = true, [17559] = true, [17560] = true }
MOCK.cd = {}
IsPlayerSpell = function(id) return MOCK.known[id] == true end
C_Spell.GetSpellCooldown = function(id) local c = MOCK.cd[id]; if c then return { startTime = c[1], duration = c[2] } end return { startTime = 0, duration = 0 } end
"""


def login(cds=None, prices=None):
    L, ns = load_addon(DATA, setup=SETUP + SPELLS)
    L.execute("MOCK.gametime = 100000")
    for spell, (start, dur) in (cds or {}).items():
        L.execute(f"MOCK.cd[{spell}] = {{ {start}, {dur} }}")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    if prices:
        L.execute("local ns, p = ...; local old = ns.Price; ns.Price = function(id) return p[id] or old(id) end", ns,
                  L.table_from(prices))
    return L, ns


def test_a_transmute_on_cooldown_and_another_characters_mooncloth_ready():
    # the transmutes share a timer here: all three end together, so they're one row
    gt = 100000
    L, ns = login({17187: (gt - 3600, 48 * 3600), 17559: (gt - 3600, 24 * 3600 * 2), 17560: (gt - 3600, 48 * 3600)},
                  prices={12360: 400000, 12359: 50000, 12363: 150000, 14342: 90000, 14256: 3000})
    now = L.eval("MOCK.now")
    # an alt's Mooncloth, ready an hour ago (noted when it logged in last)
    L.execute(f"GoldfangDB.cooldowns['Lira Ember - Testrealm'] = {{ [18560] = {now - 3600} }}")
    mine = dict(L.eval("GoldfangDB.cooldowns")[ns.CharKey()])
    assert set(mine) == {17187, 17559, 17560} and all(abs(v - (now + 47 * 3600)) < 5 for v in mine.values())
    items = list(ns.CooldownItems().values())
    assert items[0].header == "Cooldowns"
    rows = [i for i in items[1:]]
    assert len(rows) == 2
    ready, waiting = rows
    assert "Mooncloth" in ready.title and "Lira Ember" in ready.title and ready.pill == "ready"
    assert "worth 8" in ready.sub   # (9g less 2 felcloth at 30s)
    assert "Transmute: Arcanite" in waiting.title and "2 more on the same timer" in waiting.title and "Ready in 1 day 23 hours" in waiting.sub
    today = ns.CooldownTodayRow()
    assert today.title == "Cooldowns ready (1)" and "Mooncloth on Lira Ember" in today.sub
    # the chat: said once
    ns.SayCooldowns()
    ns.SayCooldowns()
    said = [m for m in chat(L) if "ready again" in m]
    assert len(said) == 1 and "Mooncloth on Lira Ember" in said[0]
    # a character you deleted (Settings > Bank and alts): none of its cooldowns, till it is brought back
    ns.SetGone("Lira Ember", True)
    assert ns.CooldownTodayRow() is None
    ns.SetGone("Lira Ember", False)
    assert "Mooncloth on Lira Ember" in ns.CooldownTodayRow().sub


def test_ready_transmutes_are_one_row_named_by_the_best_and_off_turns_the_chat_off():
    L, ns = login(prices={12360: 400000, 12359: 50000, 12363: 150000, 7078: 10000, 7082: 9000, 7076: 30000})
    rows = [i for i in list(ns.CooldownItems().values())[1:]]
    assert len(rows) == 1 and rows[0].title.startswith("Transmute: Arcanite") and "or 2 other transmutes" in rows[0].title
    L.execute("GoldfangDB.settings.cooldownNotes = false; GoldfangDB.cooldownSaid = nil")
    before = len(chat(L))
    ns.SayCooldowns()
    assert len(chat(L)) == before


def test_nothing_known_nothing_shown():
    L, ns = load_addon(DATA, setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    assert len(ns.CooldownItems()) == 0 and ns.CooldownTodayRow() is None


def test_the_profession_window_tells_the_cooldown_when_the_spell_check_cant():
    # (Forever's window is C_TradeSkillUI's; IsPlayerSpell may not count a recipe)
    L, ns = load_addon(DATA, setup=SETUP + """
      C_TradeSkillUI = C_TradeSkillUI or {}
      C_TradeSkillUI.GetRecipeInfo = function(id) if id == 18560 then return { learned = true } end end
      C_TradeSkillUI.GetRecipeCooldown = function(id) if id == 18560 then return 2 * 86400 end end
      C_TradeSkillUI.GetAllRecipeIDs = function() return { 18560 } end""")
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); MOCK.fire('TRADE_SKILL_SHOW')"); ns.LaterNow()
    now = L.eval("MOCK.now")
    mine = dict(L.eval("GoldfangDB.cooldowns")[ns.CharKey()])
    assert abs(mine[18560] - (now + 2 * 86400)) < 5
    row = list(ns.CooldownItems().values())[1]
    assert row.title.startswith("Mooncloth") and "Ready in 2 days" in row.sub


# ---- the 2026-12-21 review of 0.29.122

def test_a_ready_craft_is_said_once_however_often_its_cooldown_is_read():
    # (each read of a ready craft put its ready time at now, so every spell you cast made it "ready again" a minute later)
    L, ns = login(prices={12360: 400000, 12359: 50000, 12363: 150000})
    ns.SayCooldowns()
    for _ in range(4):
        L.execute("MOCK.now = MOCK.now + 60; MOCK.gametime = MOCK.gametime + 60; MOCK.fire('UNIT_SPELLCAST_SUCCEEDED', 'player')")
        ns.LaterNow()
        ns.SayCooldowns()
    assert len([m for m in chat(L) if "ready again" in m]) == 1


def test_a_cooldown_that_ends_and_is_used_again_is_said_again():
    L, ns = login({17187: (99000, 2000)}, prices={12360: 400000, 12359: 50000, 12363: 150000})
    L.execute("MOCK.known = { [17187] = true }; GoldfangDB.cooldowns = {}; GoldfangDB.cooldownSaid = nil")
    ns.NoteCooldowns()
    before = len([m for m in chat(L) if "ready again" in m])
    ns.SayCooldowns()
    assert len([m for m in chat(L) if "ready again" in m]) == before   # (1,000 seconds to go)
    L.execute("MOCK.now = MOCK.now + 1100; MOCK.gametime = MOCK.gametime + 1100; MOCK.cd[17187] = nil")
    ns.NoteCooldowns()
    ns.SayCooldowns()
    L.execute("MOCK.cd[17187] = { MOCK.gametime, 3600 }")
    ns.NoteCooldowns()
    L.execute("MOCK.now = MOCK.now + 3700; MOCK.gametime = MOCK.gametime + 3700; MOCK.cd[17187] = nil")
    ns.NoteCooldowns()
    ns.SayCooldowns()
    assert len([m for m in chat(L) if "ready again" in m]) == before + 2


def test_a_cooldown_started_before_the_pc_restarted():
    # (the game's start time wraps round past 2^32 ms when it's from before the PC started: 49 days came out)
    L, ns = login()
    L.execute("MOCK.gametime = 1000; MOCK.known = { [18560] = true }; GoldfangDB.cooldowns = {}"
              "; MOCK.cd[18560] = { 1000 - 86400 + 4294967.296, 96 * 3600 }")
    ns.NoteCooldowns()
    left = dict(L.eval("GoldfangDB.cooldowns")[ns.CharKey()])[18560] - L.eval("MOCK.now")
    assert abs(left - 3 * 86400) < 5


def test_no_worth_is_shown_when_a_mat_has_no_price():
    L, ns = login(prices={12360: 400000, 12359: 50000})
    L.execute("local ns = ...; local old = ns.Price; ns.Price = function(id) if id == 12363 then return nil end return old(id) end", ns)
    L.execute("MOCK.known = { [17187] = true }; GoldfangDB.cooldowns = {}")
    ns.NoteCooldowns()
    row = list(ns.CooldownItems().values())[1]
    assert "worth" not in row.sub and row.value is None


def test_a_secret_cooldown_changes_nothing():
    L, ns = login({17187: (99000, 7200)})
    before = dict(L.eval("GoldfangDB.cooldowns")[ns.CharKey()])
    L.execute("issecretvalue = function(v) return v == 777 end; MOCK.cd[17187] = { 777, 777 }")
    ns.NoteCooldowns()
    assert dict(L.eval("GoldfangDB.cooldowns")[ns.CharKey()])[17187] == before[17187]


def test_later_can_ask_for_another_while_it_runs_and_a_failure_is_reported():
    L, ns = login()
    L.execute("""local ns = ...; MOCK.ran = {}; MOCK.errs = {}
      geterrorhandler = function() return function(m) table.insert(MOCK.errs, m) end end
      for i = 1, 20 do ns.Later('a' .. i, 1, function() table.insert(MOCK.ran, i); ns.Later('b' .. i, 1, function() end) end) end
      ns.Later('bad', 1, function() error('Goldfang broke') end)""", ns)
    ns.LaterNow()
    assert len(L.eval("MOCK.ran")) == 20 and len(L.eval("MOCK.errs")) == 1


def test_a_dropped_professions_cooldown_goes():
    L, ns = login()
    now = L.eval("MOCK.now")
    L.execute(f"GoldfangDB.cooldowns = {{ [...] = {{ [18560] = {now - 100}, [17187] = {now - 100} }} }}", ns.CharKey())
    ns.NoteCooldowns()                                            # (no professions read: nothing to go by)
    assert set(L.eval("GoldfangDB.cooldowns")[ns.CharKey()].keys()) >= {18560, 17187}
    L.execute("local ns = ...; ns.MyProfessions = function() return { { name = 'Alchemy', rank = 300 } } end", ns)
    ns.NoteCooldowns()
    assert set(L.eval("GoldfangDB.cooldowns")[ns.CharKey()].keys()) == {17187, 17559, 17560}
    # both primaries dropped: none listed, and the note of your professions has none of it either
    L.execute("local ns = ...; ns.MyProfessions = function() return {} end; GoldfangDB.profs = { [ns.CharKey()] = { t = 1 } }", ns)
    ns.NoteCooldowns()
    assert L.eval("GoldfangDB.cooldowns")[ns.CharKey()] is None
