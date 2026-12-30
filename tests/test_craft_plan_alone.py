"""A profession's climb without the companion (CraftData.lua, CraftPlan.lua; 2026-12-29, the owner: "yes start on the
profession plans without the companion"): the recipes shipped with the addon are the source tables', the plan is the one
the companion would make at the same prices, and the screens show it."""
import json
import re

import pandas as pd
import pytest

pytest.importorskip("lupa.lua51")
from wowgold import analytics as A   # noqa: E402
from wowgold import dryrun as D   # noqa: E402
from wowgold import gamedata   # noqa: E402
from wowgold import opportunities as O   # noqa: E402
from wowgold import pricesnapshot, profplan, skillup   # noqa: E402
from tools import craft_data as CD   # noqa: E402

if not (CD.ROOT / "data" / "skillup").is_dir() or not CD.PRICES.is_file():
    pytest.skip("no recipe tables or release-data/ (run from the source)", allow_module_level=True)
from tests.test_addon_only_newbie import boot, page   # noqa: E402
from tests.test_opportunities import SNIPE_AH   # noqa: E402

ME = "Tarn Ember"
L_EMPTY = {}
LINE = {v: k for k, v in skillup.SKILL_LINES.items()}


@pytest.fixture(scope="module")
def bare():
    return boot("Orc", level=60)


@pytest.fixture(scope="module")
def tables():
    return CD.tables()


def _recipes(L, ns, prof, side):
    got = L.eval("function(ns, p, s) return ns.CraftBook(p, s) end")(ns, prof, side)
    return {r["sp"]: r for r in got.values()}


@pytest.mark.parametrize("prof", CD.PROFS)
def test_the_shipped_recipes_are_the_source_tables(bare, tables, prof):
    L, ns = bare
    T, R = tables
    fees = {int(k): v for k, v in T["TrainerFees"].items()}
    got = _recipes(L, ns, prof, "H")
    assert got
    for spell, r in got.items():
        src = R[spell]
        assert src["skill_line"] == LINE[prof]
        assert {x[1]: x[2] for x in r["reag"].values()} == {int(i): int(q) for i, q in src["reagents"]}
        if src["output"]:
            assert (r["item"], r["q"]) == (int(src["output"][0]), int(src["output"][1]))
        th = (T["Thresholds"].get(spell) or T["Thresholds"].get(str(spell)))
        assert list(r["th"].values()) == [int(x) for x in th]
        if r["trainer"]:
            assert list(r["trainer"].values())[:2] == [max(1, int(fees[spell][0] or 0)),
                                                           int(fees[spell][1] or 1)]   # (a free one: 1c)


def _trainers():
    """who teaches a recipe and where they stand (the game folder's quest data says: tools/craft_data.py keeps a copy)"""
    return {int(n): {"map": m, "x": 50.0, "y": 50.0, "side": s, "name": f"trainer {n}"}
            for n, (s, m) in json.loads(CD.TRAINERS.read_text(encoding="utf-8")).items()}


def _drops(bare):
    """who drops what Cooking uses, as shipped: { item: rows }, profplan.plan's drops"""
    L, ns = bare
    s, i, out = re.search(r"\tdrops = \[\[(.*?)\]\]", CD.OUT.read_text(encoding="utf-8")).group(1), 0, {}

    def get(w):
        nonlocal i
        n = 0
        for c in s[i:i + w]:
            n = n * 90 + ord(c) - (37 if ord(c) > 93 else 35)
        i += w
        return n
    while i < len(s):
        item, rows = get(3), []
        for _ in range(get(1)):
            n = get(3)
            q = ns.QNpc(n)
            if q and q.min and q.zone:
                rows.append({"npc": n, "name": q.name, "min": q.min, "max": q.max, "zone": q.zone})
        if rows:
            out[item] = rows
    return out


def _source(monkeypatch, bare, tables, profs, side):
    """the companion's planner at the shipped region prices, with the vendors and trainers the addon has"""
    L, ns = bare
    T, R = tables
    rows = pricesnapshot.read(CD.PRICES)
    prices = pd.DataFrame([{"item_id": i, "price": float(p), "DBRegionSaleAvg": float(s or p), "DBRegionSoldPerDay": float(d),
                            "name": f"i{i}"} for i, (p, s, d) in rows.items()])
    sold = {r["recipe"]["item"]: r["recipe"] for prof in profs
            for r in _recipes(L, ns, prof, side).values() if r["recipe"]}

    def vendors(con, addons, faction):   # (the ones CraftData has: Classic's vendor table isn't in the repository)
        def ask(item):
            r = sold.get(int(item))
            if not r:
                return [], None
            return [dict(p.items()) for p in (r["places"] or L_EMPTY).values()], {1: False, 2: True}.get(r["always"])
        return ask
    monkeypatch.setattr(A, "_skillup", lambda addons: (T, R))
    monkeypatch.setattr(A, "current_prices", lambda con: prices.copy())
    monkeypatch.setattr(O, "recipe_vendors", vendors)
    npcs = _trainers()
    monkeypatch.setattr(gamedata, "npcs", lambda addons: npcs)
    monkeypatch.setattr(O, "unit_deposits_lost", lambda *a, **k: (lambda i: 0))   # (not counted in the game: no history)


def _both(monkeypatch, bare, tables, prof, rank, cap, level, side, stock, drops=None):
    """(the companion's plan, the addon's) at the shipped region prices"""
    L, ns = bare
    T, R = tables
    _source(monkeypatch, bare, tables, [prof], side)
    fees = {int(k): v for k, v in T["TrainerFees"].items()}
    known = sorted(s for s, x in R.items() if rank > 1 and x["skill_line"] == LINE[prof] and s in fees
                   and (fees[s][1] or 0) <= rank and x["output"])
    py = profplan.plan(None, "-", {ME: {prof: {"rank": rank, "max": cap, "spells": known}}}, ME, prof, level=level,
                       faction=side, stock=stock, drops=drops)
    W = L.eval("""function(ns, prof, rank, max, level, side, known, stock, drops)
      local function price(i) local x = ns.PriceInfo(i); return x and ns.WorthCap(i, x.price) end
      return { prof = prof, drops = drops, rank = rank, max = max, level = level, side = side, profs = { [prof] = rank }, alts = {}, yours = 0,
        region = 0, prev = {}, price = price, sale = price, listed = function() return 0 end, minute = ns.MinuteWorth(level),
        perDay = function(i) local x = ns.PriceInfo(i); return x and x.spd or 0 end,
        held = function(i) return stock[i] or 0 end, known = function(s) return known[s] == true end } end""")(
            ns, prof, rank, cap, level, side, L.table_from({s: True for s in known}), L.table_from(stock), bool(drops))
    return py, L.eval("function(ns, W) return ns.CraftPlanWork(W, function() end) end")(ns, W)


def _points(milestones):
    return {k: s["spell"] for m in milestones for s in (m["steps"] if isinstance(m["steps"], list) else m["steps"].values())
            for k in range(s["from"], s["to"])}


@pytest.mark.parametrize("prof,rank,cap,level,side,stock", [
    ("Cooking", 1, 75, 60, "H", {}), ("Cooking", 1, 75, 60, "A", {}), ("Enchanting", 1, 75, 60, "A", {}),
    ("First Aid", 1, 75, 40, "H", {}), ("Alchemy", 1, 75, 60, "H", {}),
    ("Blacksmithing", 192, 225, 38, "H", {3575: 40, 2770: 60, 2772: 25, 7966: 3, 2840: 30}),
    ("Tailoring", 100, 150, 25, "A", {2589: 80, 2592: 60})])
def test_it_is_the_plan_the_companion_would_make(monkeypatch, bare, tables, prof, rank, cap, level, side, stock):
    py, lu = _both(monkeypatch, bare, tables, prof, rank, cap, level, side, stock)
    assert (lu["to"], lu["stop"]) == (py["to"], py["stop"])
    assert _points(lu["milestones"].values()) == _points(py["milestones"])          # the same recipe at every point
    assert lu["capital"] == pytest.approx(py["capital"], abs=5) and lu["net"] == pytest.approx(py["net"], abs=5)
    assert lu["usual"] == pytest.approx(py["usual"], abs=5)
    first = {x["item"]: x["qty"] for x in lu["milestones"][1]["mats"].values()}
    assert first == {x["item"]: x["qty"] for x in py["milestones"][0]["mats"]}


@pytest.mark.parametrize("rank,cap,level,side,stock", [(1, 75, 10, "H", {}), (100, 150, 25, "A", {2672: 6}), (243, 300, 38, "H", {}),
                                                       (1, 75, 60, "A", {})])
def test_a_meat_mobs_near_your_level_drop_is_kept_not_bought(monkeypatch, bare, tables, rank, cap, level, side, stock):
    """2026-12-29, the owner: "why cant these be done with out the companion": the drops ship with the addon"""
    drops = _drops(bare)
    assert len(drops) >= 30
    py, lu = _both(monkeypatch, bare, tables, "Cooking", rank, cap, level, side, stock, drops)
    assert (lu["to"], lu["stop"]) == (py["to"], py["stop"])
    assert _points(lu["milestones"].values()) == _points(py["milestones"])
    assert lu["capital"] == pytest.approx(py["capital"], abs=5) and lu["net"] == pytest.approx(py["net"], abs=5)
    mine = {k["item"]: (k["need"], {z: list(m.values()) for z, m in k["zones"].items()}) for k in (lu["keep"] or L_EMPTY).values()}
    assert mine == {k["item"]: (k["need"], k["zones"]) for k in py.get("keep") or []}
    rows = {x["item"]: x for m in py["milestones"] for x in m["mats"]}
    for m in lu["milestones"].values():
        for x in m["mats"].values():
            d, want = x["drop"], rows[x["item"]].get("drop")
            assert (d is None) == (want is None)
            if d:
                assert (d["on"], list(d["mobs"].values()), list(d["zones"].values()), d["min"], d["max"]) == \
                    (want["on"], want["mobs"], want["zones"], want["min"], want["max"])


COMPARE = """function(ns, side)
  local function price(i) local x = ns.PriceInfo(i); return x and ns.WorthCap(i, x.price) end
  return ns.CraftCompareWork({ side = side, price = price, sale = price, listed = function() return 0 end,
    perDay = function(i) local x = ns.PriceInfo(i); return x and x.spd or 0 end }, function() end) end"""


@pytest.mark.parametrize("side", ["H", "A"])
def test_the_professions_side_by_side_are_the_companions(monkeypatch, bare, tables, side):
    L, ns = bare
    _source(monkeypatch, bare, tables, [p for p in CD.PROFS if p != "Mining"], side)
    want = profplan.compare(None, "-", faction=side)
    got = list(L.eval(COMPARE)(ns, side).values())
    assert [r["prof"] for r in got] == [r["prof"] for r in want] and len(got) == 8
    for g, w in zip(got, want):
        for k in ("net", "capital", "usual", "train", "recipes"):
            assert g[k] == pytest.approx(w[k], abs=5), (g["prof"], k)
        assert (g["to"], g["stop"], g["crafts"]) == (w["to"], w["stop"], w["crafts"]), g["prof"]
        assert [(m["item"], m["qty"]) for m in g["mats"].values()] == [(m["item"], m["qty"]) for m in w["mats"]]
        # (the companion also counts recipes nobody can say how to get, at 300: the addon counts those for who knows them)
        book = list(_recipes(L, ns, g["prof"], side).values())
        ours, rare = {r["item"] for r in book if not r["only"]}, {r["item"] for r in book if r["only"]}
        best = w["earn"][0]["item"] if w["earn"] else None
        if best in ours:
            assert [e["item"] for e in g["earn"].values()] == [best], g["prof"]
        else:
            assert best is None or best in rare, (g["prof"], best)


# ---------------------------------------------------------------- in the game

SETUP = """MOCK.noProfessions = false; MOCK.newChar = false; MOCK.bs = 62
GetProfessions = function() return 1, 2, nil, nil, 3 end
GetProfessionInfo = function(i)
  if i == 1 then return 'Blacksmithing', 136241, MOCK.bs, 75, 0, 0, 164 end
  if i == 2 then return 'Mining', 136248, 80, 150, 0, 0, 186 end
  return 'Cooking', 133971, 40, 75, 0, 0, 185 end
MOCK.counts[2840] = 30; MOCK.counts[2835] = 12"""
RUN = """function(ns, n, fight)
  InCombatLockdown = function() return fight or false end
  local worked = 0
  for i = 1, n do
    MOCK.gametime = MOCK.gametime + 0.05
    ns.ProfPlans(ns.PlayerName())
    local f = GoldfangCraftPlan
    if f:IsShown() then worked = worked + 1; f._scripts.OnUpdate(f, 0.05) end
  end
  InCombatLockdown = function() return false end
  return worked end"""


@pytest.fixture()
def smith():
    L, ns = boot("Orc", level=22, money=60000)
    L.execute(SETUP)
    # (a clock that moves 0.1 ms a look: a slice is a few looks, so the work is spread over many frames)
    L.execute("MOCK.clock = 0; debugprofilestop = function() MOCK.clock = MOCK.clock + 0.1; return MOCK.clock end")
    return L, ns


def _run(L, ns, n=20000, fight=False):
    got = L.eval(RUN)(ns, n, fight)
    assert ns.craftPlanError is None, ns.craftPlanError
    return got


def test_it_is_worked_out_a_little_a_frame_and_never_in_a_fight(smith):
    L, ns = smith
    me = ns.PlayerName()
    assert ns.ProfPlanning("Blacksmithing")
    _run(L, ns, 400, fight=True)
    assert not list(ns.ProfPlans(me).keys())                       # (a fight: nothing's worked out)
    assert _run(L, ns) > 20                                        # (over many frames)
    pp = ns.ProfPlans(me)
    assert set(pp.keys()) == {"Blacksmithing", "Cooking"}          # (Mining is leveled by gathering)
    assert pp["Blacksmithing"]["from"] == 62 and pp["Blacksmithing"]["to"] == 225
    assert not ns.ProfPlanning("Blacksmithing")
    assert _run(L, ns, 400) == 0                                   # (done: it rests)
    assert ns.data is None or ns.data.plan is None                 # (and nothing takes it for the companion's)


def test_a_scan_of_your_own_changes_the_plan_and_its_prices(smith):
    L, ns = smith
    _run(L, ns)
    pl = ns.ProfPlans(ns.PlayerName())["Blacksmithing"]
    assert pl.region > 0 and pl.yours == 0
    who, tip = ns.ProfPlanPrices(pl)
    assert who.startswith("At your region's average prices from ") and "Scan prices" in tip
    # a scan: every item the region has, at twice its price
    L.execute("""local ns = ...
      for _, r in ipairs(ns.CraftBook('Blacksmithing', 'H')) do for _, x in ipairs(r.reag) do
        local pi = ns.PriceInfo(x[1]); if pi and pi.price then ns.SetLive(x[1], pi.price * 2, time(), 100) end end end
      ns.LastScan = function() return { t = time() } end""", ns)
    L.execute("MOCK.gametime = MOCK.gametime + 10")
    assert _run(L, ns) > 0
    after = ns.ProfPlans(ns.PlayerName())["Blacksmithing"]
    assert after.yours > 0 and after.capital > pl.capital
    # one cheap auction on its own isn't what a stack costs
    L.execute("local ns = ...; ns.SetLive(2840, 1, time(), 1); ns.LastScan = function() return { t = time() + 1 } end;"
              " MOCK.gametime = MOCK.gametime + 10", ns)
    _run(L, ns)
    mats = [x for m in ns.ProfPlans(ns.PlayerName())["Blacksmithing"]["milestones"].values() for x in m["mats"].values()]
    assert all(x["price"] != 1 for x in mats if x["item"] == 2840)


def test_the_screens_show_the_climb_without_the_companion(smith):
    L, ns = smith
    _, texts = page(L, ns, "professions")
    assert any("Working out the cheapest way to level it" in t for t in texts), texts
    _run(L, ns)
    _, texts = page(L, ns, "professions")
    joined = "\n".join(texts)
    assert "At your region's average prices from " in joined and "Click Scan prices on Goldfang's panel" in joined
    assert "Next: 62 to " in joined and "What this plan saves you" in joined
    assert "only with the companion" not in joined
    assert sum(t.startswith("Get the Goldfang companion") for t in texts) == 1
    _, today = page(L, ns, "today")
    assert any(t.startswith("Blacksmithing 62/75: ") and "The cheapest way to level it" in t for t in today), today
    assert D.plain(ns.ProfClimbRow(True).text).startswith("Blacksmithing 62/75: ")


def test_its_materials_go_on_the_buy_tab(smith):
    L, ns = smith
    _run(L, ns)
    rows, _ = page(L, ns, "professions")
    row = next(r for r in rows if r.pill == "add to Buy tab")
    row.onClick()
    buys = list(L.eval("function(ns) return (ns.CraftBuys(ns.PlayerName())) end")(ns).values())
    assert buys and all(b.prof == "Blacksmithing" and b.price > 0 for b in buys)
    todo = [x.item for x in ns.CheckTodo().values()]
    assert set(todo) & {b.item for b in buys}


def test_the_buy_tab_at_the_auction_house_works_without_the_companion(smith):
    L, ns = smith
    L.execute(SNIPE_AH)

    def shown():
        L.execute("local ns = ...; ns.AHTab('snipe'); ns.AHTab('buy'); MOCK.runTimers()", ns)
        return D.plain(L.eval("GoldfangAHFrame.list:GetText()") or ""), L.eval("GoldfangAHFrame.actionText")
    _run(L, ns)
    text, button = shown()
    assert "companion" not in text and button == "Pick what to buy for, below"
    rows, _ = page(L, ns, "professions")
    next(r for r in rows if r.pill == "add to Buy tab").onClick()
    text, button = shown()
    assert re.search(r" x\d+  not checked", text) and button.startswith("Check prices for ")
    ns.AHClick()
    assert L.eval("GoldfangAHFrame.actionText").startswith("Checking 1 of ")


def test_the_plan_follows_your_skill_and_the_rank_you_train(smith):
    L, ns = smith
    _run(L, ns)
    first = ns.ProfPlans(ns.PlayerName())["Blacksmithing"]
    assert ns.RankFee("Blacksmithing", 150) > 0                                      # (what the next rank costs, from the plan)
    L.execute("MOCK.bs = 66; MOCK.gametime = MOCK.gametime + 10")
    assert _run(L, ns, 400) == 0 and ns.ProfPlans(ns.PlayerName())["Blacksmithing"]["from"] == first["from"]   # (a few points: the same plan)
    L.execute("MOCK.bs = 75; MOCK.level = 23; MOCK.gametime = MOCK.gametime + 10")
    assert _run(L, ns) > 0 and ns.ProfPlans(ns.PlayerName())["Blacksmithing"]["from"] == 75


# ---------------------------------------------------------------- the crafts that sell, the comparison and the meat, in the game

# (a scan: every item the region has at its price, 100 up, and one craft of known's worth ten times its materials)
SCAN = """local ns, good = ...
  for i = 1, 25000 do local pi = ns.PriceInfo(i); if pi and pi.price then ns.SetLive(i, pi.price, time(), 100) end end
  if good then ns.SetLive(good, 20000, time(), 20) end
  ns.LastScan = function() return { t = time() } end; MOCK.gametime = MOCK.gametime + 10"""


def _good(L, ns):
    """a Blacksmithing craft that sells every day; what a region pays for it is made 2g, its materials stay cheap"""
    L.execute("""local ns = ...
      local was = ns.PriceInfo
      ns.KnowsRecipe = function(sp) return sp == 2663 or sp == 3320 end
      ns.PriceInfo = function(i) if i == 2853 then return { price = 20000, sale = 15000, spd = 40 } end return was(i) end""", ns)
    return 2853


def test_crafts_that_sell_need_a_fresh_scan_and_go_by_the_lower_price(smith):
    L, ns = smith
    item = _good(L, ns)
    _run(L, ns)
    assert ns.CraftSource() is None and "Click Scan prices" in ns.CraftSellWords()
    _, texts = page(L, ns, "professions")
    assert any("the recipes you know that sell for a profit there" in t for t in texts), texts
    L.execute(SCAN, ns, item)
    _run(L, ns)
    src = ns.CraftSource()
    assert src.own and ns.CraftSellWords() is None
    c = next(c for c in src.crafts.values() if c["item"] == item)
    pay = sum((r["price"] or 0) * r["qty"] for r in c["reagents"].values())
    assert 0 < c["profit"] <= 15000 * 0.95 - pay + 1 and c["cost"] == pytest.approx(pay, abs=3)   # (the region's 1g 50s, not the 2g asked)
    assert c["suggest"] == 2 and c["who"] == ns.PlayerName()                                     # (a twentieth of 40 a day)
    # the gold plan takes them, and the page shows them with whose price they go by
    p = ns.BuildPlan(60000, ns.PlayerName(), L.eval("function(i) return MOCK.counts[i] or 0 end"))
    assert any(e.c.item == item and e.n > 0 for e in p.crafts.values())
    _, texts = page(L, ns, "professions")
    joined = "\n".join(texts)
    assert "Crafts for " in joined and "at the lower of your scan's price and the region's" in joined and "Make " in joined
    assert sum(t.startswith("Get the Goldfang companion") for t in texts) == 1
    assert "only with the companion" not in joined
    # two days on, that scan is too old to craft by
    L.execute("local ns, was = ..., time(); ns.LastScan = function() return { t = was - 3 * 86400 } end; MOCK.gametime = MOCK.gametime + 10", ns)
    assert ns.CraftSource() is None and "Click Scan prices" in ns.CraftSellWords()


@pytest.mark.parametrize("change", ["spd = 0.5", "sale = 200", "listed"])
def test_a_craft_that_seldom_sells_or_only_looks_dear_is_left_out(smith, change):
    L, ns = smith
    item = _good(L, ns)
    if change != "listed":
        L.execute("local ns = ...; local was = ns.PriceInfo; ns.PriceInfo = function(i) local x = was(i);"
                  f" if i == 2853 then x.{change} end return x end", ns)
    L.execute(SCAN, ns, item)
    if change == "listed":
        L.execute("local ns = ...; ns.SetLive(2853, 20000, time(), 5000)", ns)   # (months of it up already)
    _run(L, ns)
    assert item not in [c["item"] for c in ns.CraftSource().crafts.values()]


def test_a_rare_recipe_you_know_is_one_to_sell_and_one_you_dont_is_never_a_step(smith):
    """the best earners are often recipes no trainer or vendor has: shipped for who knows them"""
    L, ns = smith
    rare = [r for r in _recipes(L, ns, "Blacksmithing", "H").values() if r["only"]]
    assert rare and not any(r["free"] or r["trainer"] or r["recipe"] for r in rare)
    L.execute(SCAN, ns, None)
    _run(L, ns)
    steps = {s["spell"] for m in ns.ProfPlans(ns.PlayerName())["Blacksmithing"]["milestones"].values() for s in m["steps"].values()}
    assert not steps & {r["sp"] for r in rare}
    r = next(r for r in rare if not r["hours"])
    L.execute("""local ns, sp, item = ...
      ns.KnowsRecipe = function(x) return x == sp end
      local was = ns.PriceInfo; ns.PriceInfo = function(i) if i == item then return { price = 9000000, sale = 9000000, spd = 5 } end return was(i) end
      ns.recipesNew = (ns.recipesNew or 0) + 1""", ns, r["sp"], r["item"])
    L.execute(SCAN, ns, r["item"])
    L.execute("local ns, item = ...; ns.SetLive(item, 9000000, time(), 20); ns.LastScan = function() return { t = time() + 1 } end", ns, r["item"])
    _run(L, ns)
    assert r["item"] in [c["item"] for c in ns.CraftSource().crafts.values()]


def test_the_post_tab_keeps_what_your_crafting_uses(smith):
    L, ns = smith
    L.execute(SNIPE_AH)
    L.execute(SCAN, ns, None)
    L.execute("local ns = ...; ns.SetLive(2840, 100, time(), 100); ns.LastScan = function() return { t = time() } end", ns)
    _run(L, ns)
    keep = ns.CraftKeep(ns.PlayerName())
    keep = keep[0] if isinstance(keep, tuple) else keep
    held = L.eval("MOCK.counts[2840]")
    assert held > 0
    p = ns.BuildPlan(60000, ns.PlayerName(), L.eval("function(i) return MOCK.counts[i] or 0 end"))
    assert ns.SpareInBags(2840, p, held) == max(0, held - (keep[2840] or 0) - p.uses(2840)) and (keep[2840] or 0) > 0


def test_every_profession_side_by_side_without_the_companion(smith):
    L, ns = smith
    _run(L, ns)
    assert _run(L, ns, 400) == 0                       # (not worked out till it's opened)
    rows, _ = page(L, ns, "professions")
    next(r for r in rows if D.plain(r.title or "") == "Compare every profession").onClick()
    _, texts = page(L, ns, "professions")
    assert any("Working out what each profession costs" in t for t in texts)
    assert _run(L, ns) > 50                            # (over many frames)
    rows, texts = page(L, ns, "professions")
    names = [D.plain(r.title or "") for r in rows]
    assert "Alchemy" in names and "Blacksmithing (yours)" in names and "Tailoring" in names
    assert any("1 to 300 at your region's prices" in t for t in texts + [D.plain(r.note or "") for r in rows])


def test_the_guide_box_says_what_meat_to_keep_here(smith):
    L, ns = smith
    _run(L, ns)
    keep = ns.ProfPlans(ns.PlayerName())["Cooking"]["keep"]
    assert keep and len(keep) > 0
    k = keep[1]
    zone = next(iter(k["zones"].keys()))
    L.execute("local ns, z = ...; ns.MyArea = function() return z end", ns, zone)
    got = ns.ProfKeepHere()
    assert got and k["name"] in D.plain(str(got.text or got.title or got.item or got)) or got.item == k["item"], got
