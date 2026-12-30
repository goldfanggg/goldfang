"""The 2026-12-07 memory pass (a fresh install was 7,434 KB after login against the 7,500 KB budget, OWN_KB): what was
made smaller gives the same answers as before, on the data a release ships (release-data/). The figure itself is pinned
in tests/test_dryrun.py (FRESH_KB); python -m wowgold.dryrun --memory says where a fresh install's memory goes.

  - the route's order (Quests.lua's ns.qdb.guide, ~1,600 quests a table slot each) packed as it loads (Pack.lua's
    ns.PackNumbers): ns.GuideOrder as the table gave it
  - the guide's quests with a step: no table of their own (GS.inGuide), told by their first step (GS.InGuide,
    GS.EachInGuide): every quest the route's steps name
  - a quest's next in chain and the item that starts it read from its row (ns.QuestChainNext, ns.QuestStartItem), not
    by decoding the quest: as the decoded quest says, for every quest
  - kept NPC and object records without a table each saying what they came from: the same fields, the same record again
  - the camps' mob names kept as numbers in one sorted list (Danger.lua): the same NPCs for each name
  - the services' places three numbers each (Services.lua): the same nearest, in a straight line
  - arrays that are done growing at their own size (ns.FitArray)"""
import re

import pytest

lupa = pytest.importorskip("lupa.lua51")

from tests.test_addon_lua import ADDON, FILES, GUIDE, GUIDE_FILES   # noqa: E402
from tests.test_guide import SETUP, asked   # noqa: E402
from wowgold import dataformat as DF   # noqa: E402
from wowgold import dryrun   # noqa: E402

REL = dryrun.ROOT / "release-data"
if not (REL / "Quests.lua").is_file():
    pytest.skip("no release-data/ (run from the source)", allow_module_level=True)
QUESTS_LUA = (REL / "Quests.lua").read_text(encoding="utf-8")
GUIDE_LUA = (REL / "GuideData.lua").read_text(encoding="utf-8")

# (whose side: UnitFactionGroup reads MOCK.faction)
FACTION = "UnitFactionGroup = function() return MOCK.faction or 'Horde' end\n"


def load(faction="Horde"):
    """Goldfang and its guide as a release ships them: the source with release-data/'s quest data in the shipped files"""
    L = lupa.LuaRuntime(unpack_returned_tuples=True)
    L.execute((dryrun.ROOT / "tests" / "wow_mock.lua").read_text(encoding="utf-8"))
    L.execute(SETUP + FACTION + f"MOCK.faction = '{faction}'")
    shipped = {DF.SHIPPED["quests"]: DF.shipped_text(QUESTS_LUA, "quests"),
               DF.SHIPPED["guide"]: DF.shipped_text(GUIDE_LUA, "guide")}
    ns = L.table()
    for name in FILES:
        L.eval("loadstring")(shipped.get(name) or (ADDON / name).read_text(encoding="utf-8"), "@" + name)("Goldfang", ns)
    gns = L.table()
    for name in GUIDE_FILES:
        L.eval("loadstring")(shipped.get(name) or (GUIDE / name).read_text(encoding="utf-8"), "@" + name)("Goldfang_Guide", gns)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang')")
    asked(L, ns)
    return L, ns


@pytest.fixture(scope="module")
def horde():
    return load("Horde")


def test_a_map_several_areas_share_is_the_zone_itself(horde):
    # 2026-12-27, the owner's farming log: a day in Stranglethorn as "Zul'Gurub" (logged in elsewhere, then went there),
    # and none of its 19 quests to take on the map. Of the areas on one map only the zone itself has NPCs in the data
    L, ns = horde
    L.globals().NS = ns
    wrong = L.execute("""local ns, has, by, wrong = NS, {}, {}, {}
      for id in ns.Rows(ns.qdb.npcs) do for z in pairs((ns.QNpc(id) or {}).spawns or {}) do has[z] = (has[z] or 0) + 1 end end
      for a, m in pairs(ns.qdb.maps) do by[m] = by[m] or {}; table.insert(by[m], a) end
      local was, shared = C_Map.GetBestMapForUnit, 0
      for m, l in pairs(by) do
        if #l > 1 then
          shared = shared + 1
          table.sort(l, function(a, b) return (has[a] or 0) > (has[b] or 0) end)
          C_Map.GetBestMapForUnit = function() return m end
          if ns.CurrentZone() ~= ns.ZoneName(l[1]) then wrong[#wrong + 1] = m .. " " .. tostring(ns.CurrentZone()) end
          if ns.AreaOfMapNow(m) ~= l[1] then wrong[#wrong + 1] = m .. " " .. tostring(ns.AreaOfMapNow(m)) end
        end
      end
      C_Map.GetBestMapForUnit = was
      return table.concat(wrong, ", ") .. "|" .. (shared >= 15 and "all" or shared)""")
    assert wrong == "|all"


LUA_TOKEN = re.compile(r"""--\[(=*)\[.*?\]\1\]|--[^\n]*|\s+|(\[(=*)\[.*?\]\3\]|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|[\w.]+|.)""", re.S)


def test_a_page_kept_as_text_loses_only_its_comments():
    # ns.LaterFile takes a page's comments and indentation out of the text it keeps: what's left is the same code, told by
    # its words and strings one by one (2026-12-27: the comments after code too)
    ROOT = dryrun.ROOT
    speed = (ROOT / "addon/Goldfang/Speed.lua").read_text(encoding="utf-8")
    trim = re.search(r'\tcode = \("\\n".*?(?=\r?\n\tlocal packed)', speed, re.S).group(0)   # (then it's packed: test_later_file.py)
    clean = lupa.LuaRuntime().eval("function(code) " + trim + " return code end")
    words = lambda s: [m.group(2) for m in LUA_TOKEN.finditer(s) if m.group(2)]
    seen = 0
    for p in sorted((ROOT / "addon").rglob("*.lua")):
        m = re.search(r"\bcore\.LaterFile\([^\n]*?\[==\[(.*?)\]==\]", p.read_text(encoding="utf-8"), re.S)
        if not m:
            continue
        seen += 1
        kept = clean(m.group(1))
        assert words(kept) == words(m.group(1)), p.name
        assert len(kept) < len(m.group(1)), p.name
    assert seen >= 17
    # (what looks like a comment inside a string stays)
    assert clean('x = "a -- b"  -- c\n') == '\nx = "a -- b"\n'


def packed_rows(name: str) -> dict[int, str]:
    """release Quests.lua's packed table: id -> row"""
    i = QUESTS_LUA.index(f"ns.qdb.{name} = ns.Packed({{")
    j = QUESTS_LUA.index("\n})", i)
    out = {}
    for line in QUESTS_LUA[i:j].replace("\\n", "\n").split("\n"):
        m = re.match(r"(-?\d+)=(.*)$", line)
        if m:
            out[int(m.group(1))] = m.group(2).rstrip('",').replace('\\"', '"')   # (a name with quotes: \"Flipfin\")
    return out


def lua_table_line(text: str, key: str) -> dict:
    """a one-line `ns.qdb.<key> = {[k]="v",...}` table: {k: v}"""
    line = next(ln for ln in text.split("\n") if ln.startswith(f"ns.qdb.{key} = {{"))
    return {(int(k) if k.isdigit() else k.strip('"')): re.sub(r"\\(.)", r"\1", v)
            for k, v in re.findall(r'\[("?[^\]"]+"?)\]="((?:[^"\\]|\\.)*)"', line)}


# ------------------------------------------------------------------------------------------------- the route's order
def test_each_quests_place_is_on_the_route_the_guide_follows(horde):
    # (2026-12-16: an older route order, ns.qdb.guide, was shipped beside the route, ~18 KB packed; 707 of its quests on
    # neither levelling route. Each quest's place is its first step on the route the guide follows for you)
    L, ns = horde
    got = L.eval("""function(ns)
      local GS = ns.GuideShared; local S = GS.steps or ns.GuideParse()
      local n, bad = 0, nil
      for q, i in pairs(S.acceptAt) do
        if i then n = n + 1; if ns.GuideOrder(q) ~= i then bad = q end end
      end
      return n, bad end""")(ns)
    assert got[0] > 500 and got[1] is None

def test_pack_numbers_leaves_any_other_table_as_it_was(horde):
    L, ns = horde
    assert L.eval("""function(ns)
      local a, b, c, d = { [1] = 'x' }, { a = 1 }, { [1] = 1.5 }, {}
      local e = setmetatable({ [1] = 2 }, {})
      return ns.PackNumbers(a) == a and ns.PackNumbers(b) == b and ns.PackNumbers(c) == c and ns.PackNumbers(d) == d
        and ns.PackNumbers(e) == e and ns.PackNumbers(nil) == nil end""")(ns)
    assert L.eval("""function(ns)
      local t = {} for i = 1, 500 do t[i * 7] = i end
      local p = ns.PackNumbers(t, 10)
      for k, v in pairs(t) do if tonumber(p[k]) ~= v then return false end end
      return p[3] == nil and p[0] == nil end""")(ns)


# ------------------------------------------------------------------------------------- the guide's quests with a step
def route_quests(raw: str) -> set[int]:
    """the quests the guide's parse() gives a step (GuideRoute.lua): a, c and t steps (p: an accept for later), one
    quest or several (q+q, q|q); spare (s), leg (z), race (r) and class (k) entries aren't steps"""
    out = set()
    for k, q in re.findall(r"([A-Za-z])([\d+|]+)", raw):
        if k == "p":
            k = "a"
        if k in "act" and len(k) == 1:
            out |= {int(x) for x in re.findall(r"\d+", q)}
    return out


@pytest.mark.parametrize("faction,side", [("Horde", "H"), ("Alliance", "A")])
def test_the_guide_has_a_step_for_every_quest_its_route_names_and_no_other(faction, side):
    L, ns = load(faction)
    steps = lua_table_line(GUIDE_LUA, "steps")
    money = L.eval("function(ns) return ns.MountMoney() and true or false end")(ns)
    want = route_quests(steps[side] + ((" " + steps.get(side + ".money", "")) if money else ""))
    assert len(want) > 1000
    got = L.eval("""function(ns)
      ns.GuideLegAreas()   -- (parses the route)
      local GS, out, n = ns.GuideShared, {}, 0
      for q in GS.EachInGuide() do n = n + 1; out[n] = q end
      return out end""")(ns)
    got = list(got.values())
    assert len(got) == len(set(got)), "a quest given twice"
    assert set(got) == want
    others = [q for q in packed_rows("quests") if q not in want][:400]
    assert L.eval("""function(ns, want, others)
      local GS = ns.GuideShared
      for _, q in ipairs(want) do if not GS.InGuide(q) then return 'missing ' .. q end end
      for _, q in ipairs(others) do if GS.InGuide(q) then return 'extra ' .. q end end
      return GS.inGuide == nil and 'ok' or 'a table again' end""")(ns, L.table_from(sorted(want)), L.table_from(others)) == "ok"


# ----------------------------------------------------------------------------- fields read from a quest's row alone
def test_a_quests_next_in_chain_and_starting_item_read_from_its_row_are_the_decoded_quests(horde):
    L, ns = horde
    bad = L.eval("""function(ns)
      local bad, n = {}, 0
      for id in ns.Rows(ns.qdb.quests) do
        n = n + 1
        local Q = ns.Quest(id)
        local st = Q and Q.start
        local item = nil
        if st and not (st[1] and st[1][1]) and not (st[2] and st[2][1]) and st[3] and st[3][1] then item = st[3][1] end
        if ns.QuestChainNext(id) ~= Q.nxt then bad[#bad + 1] = 'next ' .. id end
        if ns.QuestStartItem(id) ~= item then bad[#bad + 1] = 'item ' .. id end
        if ns.GuideStartItem(id) ~= item then bad[#bad + 1] = 'guide item ' .. id end
      end
      return table.concat(bad, ', '), n end""")(ns)
    assert bad[0] == "" and bad[1] > 3000, bad[0][:500]
    # (a table row, an older file's or a test's: as the decoded quest says)
    assert L.eval("""function(ns)
      local was = ns.qdb.quests
      ns.qdb.quests = { [5] = { 'Old', 3, 1, 12, { {}, {}, { 77 } }, nil, nil, nil, 6 } }
      local ok = ns.QuestChainNext(5) == 6 and ns.QuestStartItem(5) == 77 and ns.QuestStartItem(9) == nil
      ns.qdb.quests = was
      return ok end""")(ns)


def test_the_routes_quests_an_item_starts_are_read_once_and_the_same(horde):
    L, ns = horde
    bad = L.eval("""function(ns)
      ns.GuideLegAreas()
      local GS, bad, items = ns.GuideShared, {}, 0
      for q in GS.EachInGuide() do
        local want = ns.QuestStartItem(q)
        if GS.steps.itemStart[q] ~= want then bad[#bad + 1] = q end
        if want then items = items + 1 end
      end
      return table.concat(bad, ','), items end""")(ns)
    assert bad[0] == "" and bad[1] > 5


def test_a_quests_place_objective_is_the_datas(horde):
    L, ns = horde
    trig = lua_table_line(GUIDE_LUA, "trig")
    assert len(trig) > 50
    got = L.eval("""function(ns, ids) local out = {}
      for _, q in ipairs(ids) do local t = ns.GuideTrigOf(q); out[q] = t and { t.area, t.x, t.y } or false end
      return out end""")(ns, L.table_from(list(trig)))
    for q, v in trig.items():
        assert got[q] and list(got[q].values()) == [float(n) for n in v.split(",")], (q, v)
    others = [q for q in packed_rows("quests") if q not in trig][:300]
    assert L.eval("function(ns, ids) for _, q in ipairs(ids) do if ns.GuideTrigOf(q) then return q end end end")(
        ns, L.table_from(others)) is None


# --------------------------------------------------------------------------------------- kept NPC and object records
def test_npc_and_object_records_have_the_rows_fields_and_are_kept(horde):
    L, ns = horde
    npcs, objects = packed_rows("npcs"), packed_rows("objects")
    sample_n = sorted(npcs)[::25]
    sample_o = sorted(objects)[::5]
    got = L.eval("""function(ns, ns_ids, os_ids)
      local out = {}
      local function pts(sp) local t = {} for z, p in pairs(sp or {}) do t[#t + 1] = z .. ':' .. #p end table.sort(t) return table.concat(t, '|') end
      for _, id in ipairs(ns_ids) do
        local n = ns.QNpc(id)
        out['n' .. id] = table.concat({ n.name or '', tostring(n.min), tostring(n.max), tostring(n.zone), n.f or '', n.floor or '',
          n.path and 'path' or '', pts(n.spawns), tostring(ns.QNpc(id) == n) }, '/')
      end
      for _, id in ipairs(os_ids) do
        local o = ns.QObject(id)
        out['o' .. id] = table.concat({ o.name or '', tostring(o.zone), o.floor or '', pts(o.spawns), tostring(ns.QObject(id) == o) }, '/')
      end
      return out end""")(ns, L.table_from(sample_n), L.table_from(sample_o))

    def spawn_text(raw):
        parts = []
        # ("zone!" two characters a coordinate, quests format 2; "zone:" as text)
        for z, how, pts in re.findall(r"(\d+)([:!])([^|]+)", raw or ""):
            parts.append(f"{int(z)}:{len(pts) // 2 if how == '!' else len([v for v in pts.split(',') if v])}")
        return "|".join(sorted(parts))

    for id in sample_n:
        f = (npcs[id].split("\t") + [""] * 8)[:8]
        want = "/".join([f[0], str(int(f[1])) if f[1] else "nil", str(int(f[2])) if f[2] else "nil", str(int(f[3])) if f[3] else "nil",
                         f[4], f[7], "path" if f[6] else "", spawn_text(f[5]), "true"])
        assert got[f"n{id}"] == want, (id, npcs[id][:200])
    for id in sample_o:
        f = (objects[id].split("\t") + [""] * 4)[:4]
        want = "/".join([f[0], str(int(f[1])) if f[1] else "nil", f[3], spawn_text(f[2]), "true"])
        assert got[f"o{id}"] == want, (id, objects[id][:200])
    # where you found one (Learn.lua) or other saved data: a new record, with the same fields from the data
    assert L.eval("""function(ns, id)
      local a = ns.QNpc(id)
      ns.db = setmetatable({}, { __index = ns.db })
      local b = ns.QNpc(id)
      return a ~= b and a.name == b.name and a.zone == b.zone and ns.QNpc(id) == b end""")(ns, sample_n[0])


# ------------------------------------------------------------------------------------------------- the camps' names
def test_each_camps_mob_name_finds_exactly_the_npcs_of_that_name(horde):
    L, ns = horde
    by_name: dict[str, set[int]] = {}
    for id, row in packed_rows("npcs").items():
        by_name.setdefault(row.split("\t")[0], set()).add(id)
    camps = lua_table_line(GUIDE_LUA, "camps")
    names = set()
    from wowgold import camps as CM
    for raw in camps.values():
        for _, _, _, lo, _, _, f, name, _ in CM.parse(raw):
            if f == "" and lo <= 63:   # (holdable: the camps a hold looks at, Danger.lua)
                names.add(name)
    assert len(names) > 1000
    got = L.eval("""function(ns, names) local out = {}
      for _, nm in ipairs(names) do out[nm] = table.concat(ns.DangerCampIds(nm), ',') end return out end""")(
        ns, L.table_from(sorted(names)))
    for nm in names:
        assert got[nm] == ",".join(str(i) for i in sorted(by_name.get(nm, ()))), nm


# ------------------------------------------------------------------------------------------------- services' places
@pytest.mark.parametrize("kind", ["repair", "food", "mail", "flight", "general"])
def test_the_nearest_service_in_a_straight_line_is_the_one_looking_through_them_all_finds(horde, kind):
    L, ns = horde
    res = L.eval("""function(ns, kind)
      local side = UnitFactionGroup('player') == 'Alliance' and 'A' or 'H'
      local out = {}
      for _, at in ipairs({ { 0.1, 0.1 }, { 0.4, 0.45 }, { 0.5, 0.5 }, { 0.93, 0.2 } }) do
        MOCK.px, MOCK.py = at[1], at[2]
        ns.ServicePlacesReset()
        local t, yards = ns.NearestService(kind, true)
        -- (looking through them all: the first nearest in the list's order)
        local mc, mn, mw = ns.PlayerWorld()
        local best, bd
        for _, thing in ipairs(ns.ServiceList(kind)) do
          if not thing.f or thing.f:find(side, 1, true) then
            for area, pts in pairs(thing.spawns) do
              for i = 1, #pts - 1, 2 do
                local c, n, w = ns.WorldPos({ area = area, x = pts[i], y = pts[i + 1] })
                if c == mc then
                  local d = math.sqrt((n - mn) ^ 2 + (w - mw) ^ 2)
                  if not bd or d < bd then best, bd = { area = area, x = pts[i], y = pts[i + 1], who = thing.name }, d end
                end
              end
            end
          end
        end
        out[#out + 1] = (t and (t.area .. ' ' .. t.x .. ' ' .. t.y .. ' ' .. t.who .. ' ' .. string.format('%.3f', yards)) or 'none')
          .. ' | ' .. (best and (best.area .. ' ' .. best.x .. ' ' .. best.y .. ' ' .. best.who .. ' ' .. string.format('%.3f', bd)) or 'none')
      end
      return out end""")(ns, kind)
    lines = list(res.values())
    assert any("none" not in ln for ln in lines)
    for ln in lines:
        a, b = ln.split(" | ")
        assert a.rsplit(" ", 1)[1] == b.rsplit(" ", 1)[1], ln   # the same distance (the same one, or one as near)


# ------------------------------------------------------------------------------------------------ arrays at their size
def test_fit_array_keeps_an_arrays_values_and_leaves_short_and_very_long_ones(horde):
    L, ns = horde
    assert L.eval("""function(ns)
      local t = {} for i = 1, 300 do t[i] = (i % 3 == 0) and false or i end
      local f = ns.FitArray(t)
      if f == t or #f ~= 300 then return false end
      for i = 1, 300 do if f[i] ~= t[i] then return false end end
      local s = { 1, 2, 3 }
      local big = {} for i = 1, 5000 do big[i] = i end
      return ns.FitArray(s) == s and ns.FitArray(big) == big and #ns.FitArray(t, 100) == 100 end""")(ns)

# ---------------------------------------------------------------- 2026-12-14: your side's and class's part of the data
# (a fresh install at 7,299 KB of its 7,300 KB budget: the other side's routes, reputations, dungeon and event runs and
# farms, other classes' trainers, and the other side's service NPCs dropped at login, ns.KeepYourPart; the camps' elite
# names read without parsing an area; a gathering node's zones read when first asked for)
SERVICE_KINDS = re.findall(r'\["([^"]+)"\]=', next(ln for ln in QUESTS_LUA.split("\n") if ln.startswith("ns.qdb.svc = {")))


def services(L, ns, kinds):
    """each kind's ns.ServiceList, as text (read again: ns.ServicePlacesReset empties its cache)"""
    return dict(L.eval("""function(ns, kinds)
      ns.ServicePlacesReset()
      local out = {}
      for _, kind in ipairs(kinds) do
        local l = {}
        for _, t in ipairs(ns.ServiceList(kind)) do
          local sp = {}
          for area, pts in pairs(t.spawns) do sp[#sp + 1] = area .. ':' .. table.concat(pts, ',') end
          table.sort(sp)
          l[#l + 1] = t.id .. '@' .. tostring(t.f) .. '@' .. t.name .. '@' .. table.concat(sp, '|')
        end
        out[kind] = table.concat(l, '#')
      end
      return out end""")(ns, L.table_from(kinds)).items())


@pytest.mark.parametrize("faction,side,other", [("Horde", "H", "A"), ("Alliance", "A", "H")])
def test_only_your_sides_and_classs_part_of_the_quest_data_is_kept_and_reads_the_same(faction, side, other):
    L, ns = load(faction)
    steps = lua_table_line(GUIDE_LUA, "steps")
    assert side in steps and other in steps and other + ".all" in steps
    mine = [k for k in SERVICE_KINDS if not k.startswith("Class") or k in ("ClassWarrior", "ClassHunter pets")]
    before = services(L, ns, mine)
    route = L.eval("function(ns) ns.GuideLegAreas(); local out = {} for q in ns.GuideShared.EachInGuide() do out[#out + 1] = q end return out end")(ns)
    ns.KeepYourPart()
    q = L.eval("(...).qdb", ns)
    # the other side's routes and per-side tables gone, yours as they were
    assert sorted(q.steps) == sorted(k for k in steps if k == side or k.startswith(side + "."))
    for k in q.steps:
        assert q.steps[k] == steps[k]
    for k in ("rep", "farms", "dsteps", "esteps", "dungeons", "drun"):
        assert q[k][other] is None and q[k][side] is not None, k
    # your class's trainer spells and costs, not another's
    assert list(q.trainSpells) == ["WARRIOR"] and list(q.train) == ["WARRIOR"]
    # every service list read the same (the other side's NPCs were passed over there), another class's trainers gone
    assert services(L, ns, mine) == before
    assert q.svc["ClassMage"] is None and q.svc["ClassWarrior"] is not None and q.svc["ClassHunter pets"] is not None
    # the guide's route the same
    L.execute("(...).GuideShared.steps = nil", ns)
    again = L.eval("function(ns) ns.GuideLegAreas(); local out = {} for q in ns.GuideShared.EachInGuide() do out[#out + 1] = q end return out end")(ns)
    assert sorted(again.values()) == sorted(route.values())


def test_nothing_is_dropped_when_the_game_wont_say_your_side():
    L, ns = load("Horde")
    L.execute("UnitFactionGroup = function() return nil end; (...).keptKey = nil", ns)
    n = len(list(L.eval("(...).qdb.steps", ns)))
    ns.KeepYourPart()
    assert len(list(L.eval("(...).qdb.steps", ns))) == n and L.eval("(...).qdb.rep.A ~= nil", ns)


def test_a_camps_elite_is_told_from_its_areas_camps_as_before(horde):
    L, ns = horde
    # (as the area parsed whole said it: Danger.lua's campsOf, each camp's fields in turn)
    from wowgold import camps as CM
    n = 0
    for area, raw in lua_table_line(GUIDE_LUA, "camps").items():
        want: dict[str, bool] = {}
        for c in CM.parse(raw):
            want[c[7]] = want.get(c[7], False) or c[5]
        assert {name: ns.CampElite(area, name) for name in want} == want, area
        assert ns.CampElite(area, "No Such Mob") is None
        n += len(want)
    assert n > 2000
    assert ns.CampElite(999999, "Kobold") is None


def test_a_gathering_nodes_zones_are_read_when_first_asked_for(horde):
    L, ns = horde
    nodes = dict(re.findall(r'\["([^"]+)"\]="([^"]*)"', next(ln for ln in QUESTS_LUA.split("\n") if ln.startswith("ns.qdb.nodes = {"))))
    assert len(nodes) > 20
    got = L.eval("""function(ns, names) local out = {}
      for _, nm in ipairs(names) do
        local r = ns.NodeRow(nm)
        local unread = rawget(r, 'zones') == nil
        local z = {}
        for _, x in ipairs(r.zones) do z[#z + 1] = x.area .. ':' .. x.count .. ':' .. x.x .. ',' .. x.y end
        out[nm] = (unread and 'U' or 'R') .. '|' .. tostring(r.kind) .. '|' .. tostring(r.need) .. '|' .. table.concat(z, ';')
          .. '|' .. tostring(ns.NodeRow(nm) == r and r.zones == ns.NodeRow(nm).zones)
      end
      return out end""")(ns, L.table_from(sorted(nodes)))
    for name, raw in nodes.items():
        kind, need, zones = re.match(r"^([A-Za-z]):(\d+)\|(.*)$", raw).groups()
        want = ";".join(f"{a}:{n}:{float(x):g},{float(y):g}" for a, n, x, y in re.findall(r"(\d+):(\d+):([\d.]+),([\d.]+)", zones))
        flag, k, nd, z, same = got[name].split("|")
        assert (k, nd, same) == (kind, need, "true"), name
        assert ";".join(f"{a}:{n}:{float(x):g},{float(y):g}" for a, n, x, y in
                        (re.match(r"(\d+):(\d+):([\d.]+),([\d.]+)", one).groups() for one in z.split(";") if one)) == want, name


QUEST_LOOK = """function(ns)
  local out = {}
  local function say(v, d)
    if type(v) ~= 'table' then return tostring(v) end
    if d > 5 then return '...' end
    local ks, l = {}, {}
    for k in pairs(v) do if k ~= 'where' then ks[#ks + 1] = k end end   -- (where: the scan's own note)
    table.sort(ks, function(a, b) return tostring(a) < tostring(b) end)
    for _, k in ipairs(ks) do l[#l + 1] = tostring(k) .. '=' .. say(v[k], d + 1) end
    return '{' .. table.concat(l, ',') .. '}'
  end
  for id in ns.Rows(ns.qdb.quests) do
    local Q = ns.Quest(id)
    local mine = ns.qdb.quests[id]:match('^' .. ('[^\\t]*\\t'):rep(17) .. '([^\\t]*)') ~= (ns.Side() == 'H' and 'A' or 'H')
    out[id] = (mine and say(Q, 0) or say({ Q.name, Q.lvl, Q.req, Q.zone, Q.cls, Q.races, finish = Q.finish, obj = Q.obj, counts = Q.counts }, 0))
      .. tostring(ns.NotYourStart(Q)) .. tostring(ns.QuestLevelOf(id)) .. tostring(ns.QuestCanTake and ns.QuestCanTake(id))
  end
  local av = {}
  for i, z in ipairs({ 'Durotar', 'Elwynn Forest', 'Stranglethorn Vale', 'The Barrens', 'Ashenvale' }) do
    ns.InvalidateQuests(); av[i] = { ns.AvailableQuests(i * 9, z, true) }
  end
  out[0] = say(av, 0)
  return out end"""


@pytest.mark.parametrize("faction,other", [("Horde", "A"), ("Alliance", "H")])
def test_the_other_sides_quests_keep_what_a_player_could_need_and_yours_are_whole(faction, other):
    L, ns = load(faction)
    L.execute("UnitRace = function() return %s end; (...).InvalidateQuests()" % ("'Tauren', 'Tauren', 6" if faction == "Horde" else "'Human', 'Human', 1"), ns)
    look = L.eval(QUEST_LOOK)
    before = dict(look(ns).items())
    size = lambda: L.eval("function(ns) local n = 0 for _, b in ipairs(getmetatable(ns.qdb.quests).packed) do n = n + #b end return n end")(ns)  # noqa: E731
    was, givers = size(), sum(1 for ln in before.values() if ln)
    ns.KeepYourPart()
    L.execute("collectgarbage() collectgarbage()")
    after = dict(look(ns).items())
    assert givers > 5000 and size() < was - 40000
    assert {k for k in before if before[k] != after.get(k)} == set()
