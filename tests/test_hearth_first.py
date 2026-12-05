"""The far stop first, then home (Guide.lua's hearthFirst, 2026-11-28 in game, the owner, a level 13 Undead paladin at
Agamand Mills: sent 780 yd to Brill for the one hand-in left there, then 1,780 yd back west to Bandarion Keep; "why is
it sending me to town now rather than handing in the quest at Bandarion Keep and then hearthing back?").

The test world: Thousand Needles (map 1441) made 3,000 yards across, a map percent 30 yards. You stand at 36, 42; your
home inn at 80, 80 with a hand-in ready by it (Town Errand); West Errand's giver at 10, 40, 780 yards from you and 2,430
from town."""
import pytest

pytest.importorskip("lupa.lua51")

from wowgold import questdb as QD
from tests.test_addon_lua import load_addon
from tests.test_opportunities import DATA, SETUP as OPP_SETUP
from tests.test_quests import DB
from tests.test_guide import SETUP, _q, asked


def _npc(name, x, y):
    return {"name": name, "min": 30, "max": 30, "zone": 400, "f": "H", "spawns": {400: [(x, y)]}}


_NPCS = {**DB["npcs"], 50: _npc("Town Clerk", 80.0, 81.0), 51: _npc("West Scout", 10.0, 40.0),
         52: _npc("Town Cook", 81.0, 80.0), 53: _npc("Mid Farmer", 60.0, 60.0)}
_QUESTS = {**DB["quests"], 170: _q("Town Errand", 25, 50), 171: _q("West Errand", 25, 51),
           172: _q("Town Supper", 25, 52), 173: _q("Mid Errand", 25, 53)}
BACK = "z400 t170 a171 t171 a172 t172"      # town, out, back to town
ON = "z400 t170 a171 t171 a173 t173"        # town, out, on (Mid Farmer: nearer town than the scout)


def _boot(route, quests=_QUESTS, ready=True):
    db = dict(DB, maps={400: 1441, 17: 1413}, steps={"H": route}, quests=quests, npcs=_NPCS)
    L, ns = load_addon(DATA, setup=OPP_SETUP + SETUP)
    L.execute("""C_Map.GetWorldPosFromMapPos = function(map, v) return 1, { x = (1 - v.y) * 3000, y = (1 - v.x) * 3000 } end""")
    L.eval("loadstring")(QD.render(db, 0), "@Quests.lua")("Goldfang", ns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    L.execute("MOCK.fire('PLAYER_LOGIN')")
    L.execute("MOCK.lvl = 26; MOCK.px, MOCK.py = 0.36, 0.42")
    L.execute("MOCK.log = { { id = 170, title = 'Town Errand', complete = true, objs = {} } }")
    me = ns.PlayerName()
    L.execute(f"""GoldfangDB.travel = GoldfangDB.travel or {{}}
      GoldfangDB.travel['{me}'] = GoldfangDB.travel['{me}'] or {{ fp = {{}}, nodes = {{}} }}
      GoldfangDB.travel['{me}'].home = {{ area = 400, x = 80, y = 80, name = 'Far Inn' }}
      MOCK.counts[6948] = 1; GetItemCooldown = nil
      C_Container = C_Container or {{}}
      C_Container.GetItemCooldown = function() return {'0, 0' if ready else '1, 1200'} end""")
    ns.GuideInvalidate()
    return L, ns


def test_the_route_comes_back_to_town_so_the_far_stop_goes_first():
    L, ns = _boot(BACK)
    first = ns.GuideSteps(3)[1]
    assert first.st.k == "a" and first.st.q == 171
    assert first.why == "on the way: then back to Far Inn, as the route goes there after"


def test_without_it_the_hearth_to_town_came_first():
    # (the owner's case as it was: town first, then the long walk out)
    L, ns = _boot(BACK)
    ns.GuideHearthFirstSet(False)
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Hearth to Far Inn"


def test_on_from_town_after_it_the_far_stop_then_the_hearth():
    L, ns = _boot(ON)
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 171 and first.why == "nearer from here: then hearth to Far Inn"
    # done there: the next step is the town's hand-in, 2,430 yd off, and the hearth gets you there
    L.execute("MOCK.done = MOCK.done or {}; MOCK.done[171] = true")
    L.execute("IsQuestFlaggedCompleted = function(q) return q == 171 end; C_QuestLog.IsQuestFlaggedCompleted = IsQuestFlaggedCompleted")
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].title == "Hearth to Far Inn"


def test_on_from_town_needs_the_hearth_ready():
    L, ns = _boot(ON, ready=False)
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 170 and first.st.k == "t"


def test_not_a_stop_the_town_leads_to():
    # (West Errand follows Town Errand in its chain: the town's hand-in comes first)
    quests = {**_QUESTS, 171: _q("West Errand", 25, 51, pre=[170])}
    L, ns = _boot(BACK, quests=quests)
    assert ns.GuideSteps(3)[1].title == "Hearth to Far Inn"


def test_not_when_you_are_in_town():
    L, ns = _boot(BACK)
    L.execute("MOCK.px, MOCK.py = 0.79, 0.79")
    ns.GuideInvalidate()
    first = ns.GuideSteps(3)[1]
    assert first.st.q == 170


def test_the_cooldown_as_forevers_client_has_it():
    # (2026-11-28 in game: no GetItemCooldown on Forever, C_Container's instead; the stone at 37 minutes was taken as
    # ready and "Hearth to Gallows' End Tavern" offered)
    L, ns = _boot(ON, ready=False)
    assert ns.HearthLeft() > 1000   # (started at 1, an hour-long stone: 1,200 s on it from then)
    assert ns.HearthHome()[1] is False


def test_no_cooldown_function_at_all_then_when_you_last_hearthed():
    L, ns = _boot(ON)
    L.execute("C_Container.GetItemCooldown = nil; C_Item.GetItemCooldown = nil; GetItemCooldown = nil")
    assert ns.HearthLeft() == 0
    me = ns.PlayerName()
    L.execute(f"MOCK.now = time(); time = function() return MOCK.now end; GoldfangDB.travel['{me}'].hearthAt = MOCK.now - 600")
    assert ns.HearthLeft() == 3000 and ns.HearthHome()[1] is False
    ns.GuideInvalidate()
    assert ns.GuideSteps(3)[1].st.q == 170   # (no hearth to count on: town first, on foot)
