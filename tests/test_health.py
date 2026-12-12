"""Goldfang 0.11.1: the game says when the pipeline's data is stale or a step failed (Status.lua), and money spent
out in the world (a trainer, a flight) isn't counted as a lower earning rate."""
from pathlib import Path

import pandas as pd

from wowgold import activity as ACT
from wowgold import addon as W
from tests.test_addon_lua import load_addon
from tests.test_analytics import T0, addons, con  # noqa: F401  (pytest fixtures)
from tests.test_opportunities import DATA, SETUP, strip


def boot(status_lua="", generated_ago=3600):
    data = DATA.replace("generated = 1794500000 - 3600", f"generated = 1794500000 - {generated_ago}", 1)
    L, ns = load_addon(data, setup=SETUP)
    if status_lua:
        chunk = L.eval("loadstring")(status_lua, "@Status.lua")
        chunk("Goldfang", ns)
    L.execute("MOCK.chat = {}; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    return L, ns


def today(L):
    L.execute("SlashCmdList.GOLDFANG('today')")
    return [strip(d["text"] or "") for d in L.execute("return GoldfangCurrentItems()").values()]


def chat(L):
    return [strip(m) for m in L.execute("return MOCK.chat").values()]


def problems(L):
    L.execute("SlashCmdList.GOLDFANG('today')")
    return [strip(d["title"]) for d in L.execute("return GoldfangCurrentItems()").values()
            if (d["title"] or "").endswith("· click for details")]


def test_a_failed_pipeline_step_shows_in_game():
    status = W.render_status_lua(["addon: FAILED (ValueError: cannot convert float NaN to integer)"], at=1794500000 - 600)
    assert "\\u" not in status
    L, ns = boot(status)
    rows = today(L)
    assert any(r.startswith("Companion problem") and "ValueError" in r for r in rows)
    assert any("Companion problem" in m for m in chat(L))           # and once in chat at login


def test_data_already_old_when_it_loaded_says_so_and_fresh_data_doesnt():
    L, ns = boot(W.render_status_lua([], at=1794500000), generated_ago=5 * 3600)
    assert any("5 h old when it loaded" in r for r in today(L))
    L, ns = boot(W.render_status_lua([], at=1794500000), generated_ago=1800)
    assert len(list(ns.DataHealth().values())) == 0
    # playing for hours after loading fresh data isn't a warning (that's /reload, in the grey footer)
    L.execute("MOCK.now = MOCK.now + 6 * 3600")
    assert len(list(ns.DataHealth().values())) == 0


def test_gf_check_never_prints_a_negative_age():
    # 2026-11-22: a PC clock behind the data's timestamp printed "-10 min old"
    L, ns = boot(generated_ago=-600)
    data = next(c for c in ns.SelfCheck().values() if c.what == "Companion data")
    assert data.detail == "just now"
    L.execute("SlashCmdList.GOLDFANG('check')")
    import re
    assert not any(re.search(r"-\d+ (min|h) old", m) for m in chat(L))


def test_status_file_lists_problems_and_install_keeps_it(tmp_path, monkeypatch):
    dst = tmp_path / "Goldfang"
    dst.mkdir()
    monkeypatch.setattr(W, "addon_dir", lambda cfg: dst)
    W.write_status({}, ['report: FAILED (KeyError: "x")'])
    s = (dst / "Status.lua").read_text(encoding="utf-8")
    assert 'problems = { "report: FAILED (KeyError: \\"x\\")" }' in s


def test_money_spent_out_in_the_world_is_not_field_money():
    L, ns = boot()
    L.execute("MOCK.money = MOCK.money + 500; MOCK.fire('PLAYER_MONEY')")     # looted coin
    L.execute("MOCK.money = MOCK.money - 2000; MOCK.fire('PLAYER_MONEY')")    # a trainer
    assert ns.session.fieldMoney == 500 and ns.session.spentMoney == -2000


def test_measured_rates_ignore_spending_logged_before_the_fix(con):  # noqa: F811
    # 40 grinding minutes: 10s of coin, and a 20s trainer fee logged as field money by an older version
    rows = [(T0 + 60 * i, 1000 if i == 0 else -2000 if i == 1 else 0) for i in range(40)]
    con.executemany("INSERT INTO addon_minutes (character, t, field_secs, xp, money) VALUES ('Tarn Ember', ?, 60, 50, ?)", rows)
    con.executemany("INSERT INTO addon_loot (character, t, kind, item_id, qty, zone) VALUES ('Tarn Ember', ?, 'mob', 0, 1, NULL)", [(T0 + 60 * i - 5,) for i in range(40)])
    m = ACT.measured(con, "Tarn Ember", None)
    assert m["grinding"]["money"] == 1000


TRAIN = """
  advice = { ["Tarn Ember"] = { options = {
    { key = "train:Tarn Ember:Mining", verdict = "do", title = "Train Mining", steps = { "Tarn Ember: visit the Mining trainer (45s 00c)" } } } } },
  altPlans = { ["Tarn Ember"] = { level = 28, gold = 1000, profs = { Mining = "134/150" }, todo = {
    { kind = "train", title = "Train Expert Mining", sub = "Cap 150 to 225", prof = "Mining", fee = 4500, urgent = false } } } },
"""
PROFS = """
GetProfessions = function() return 1, nil end
GetProfessionInfo = function(i) return "Mining", 0, 134, MOCK.miningCap or 150 end
"""


def test_a_rank_you_just_trained_drops_off_without_a_reload():
    # 2026-11-14: Oro trained Skinning and the step stayed until the pipeline saw it
    data = DATA.replace("plan = {", "plan = {" + TRAIN, 1)
    L, ns = load_addon(data, setup=SETUP + PROFS)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    text = strip(ns.SummaryText("Tarn Ember", 100000))
    assert "visit the Mining trainer" in text
    L.execute("SlashCmdList.GOLDFANG('today')")
    row = next(d for d in L.execute("return GoldfangCurrentItems()").values() if d["title"] == "Train Mining")
    assert strip(row["sub"]).startswith("Visit the Mining trainer")
    L.execute("MOCK.miningCap = 225; MOCK.fire('SKILL_LINES_CHANGED')")      # trained Expert
    assert "Mining trainer" not in strip(ns.SummaryText("Tarn Ember", 100000))
    L.execute("SlashCmdList.GOLDFANG('alts')")
    assert not [d for d in L.execute("return GoldfangCurrentItems()").values() if d["title"] == "Train Expert Mining"]


def test_the_crafting_tab_is_named_for_any_profession_and_uses_its_icon():
    L, ns = load_addon(DATA.replace("plan = {", """plan = { profPlans = { ["Tarn Ember"] = { Leatherworking = { from = 55, capNow = 75, to = 150,
      milestones = { { skill = 125, capital = 1000, net = -300, crafts = { { name = "Fine Leather Belt", n = 105 } } } } } } },""", 1),
                       setup=SETUP)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('crafting')")
    # (Professions' Crafting tab since 2026-12-11)
    assert strip(L.execute("return GoldfangDetailsFrame.buttons.professions.label:GetText()")) == "Professions"
    assert L.execute("return GoldfangDB.settings.details.tabs.professions") == "crafting"
    rows = [r for r in L.execute("return GoldfangCurrentItems()").values() if not (r.lead or r.tabs)]
    assert rows[0]["header"] == "Leatherworking 55/75"   # (its rank in the header since the coach, 2026-12-07)
    assert next(r for r in rows if r["title"] == "To 125")["icon"].endswith("Trade_LeatherWorking")


def test_refined_deeprock_salt_is_not_a_vendor_mat(addons):  # noqa: F811
    from wowgold import analytics as A
    p = Path(addons) / "SkillUpForever" / "Data" / "Vendor.lua"
    p.write_text("local _, ns = ...\nns.VendorPrices = { [2320] = 10, [15409] = 4000 }\n", encoding="utf-8")
    A._skillup.cache_clear()
    from wowgold import skillup
    skillup.load.cache_clear()
    buy, _ = A.vendor_prices(addons)
    assert buy == {2320: 10}


NEXT = """plan = { profPlans = { ["Tarn Ember"] = { Blacksmithing = { from = 112, capNow = 150, to = 150,
  milestones = { { skill = 125, capital = 3400, net = -5000, crafts = {},
    steps = {
      { item = 3241, n = 28, from = 112, to = 115, ah = 28, sale = 420, vendor = 40, made = 1, learn = 0, reagents = { { item = 2838, qty = 1 } } },
      { item = 3848, spell = 7408, n = 15, from = 115, to = 125, ah = 10, sale = 1994, vendor = 915, made = 1, learn = 600,
        reagents = { { item = 2841, qty = 6 }, { item = 2880, qty = 4 } } } },
    mats = { { item = 2841, qty = 90, price = 167, make = { prof = "Mining", cost = 132, crafts = { { item = 2840 }, { item = 3576 }, { item = 2841 } },
        recipes = { { item = 2840, out = 1, inputs = { { item = 2770, qty = 1 } } }, { item = 3576, out = 1, inputs = { { item = 2771, qty = 1 } } },
                   { item = 2841, out = 2, inputs = { { item = 2840, qty = 1 }, { item = 3576, qty = 1 } } } },
        buy = { { item = 2770, per = 0.5, price = 106 }, { item = 2771, per = 0.5, price = 159 } } } },
      { item = 2880, qty = 60, price = 100, vendor = true }, { item = 2838, qty = 28, price = 335 } } } } } } },"""


def test_crafting_tab_says_what_to_make_and_what_to_buy_next():
    # 2026-11-14: "blacksmithing guide isn't clear, do i buy mats, what mats, what do I create?"
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    for i, n in {3241: "Heavy Weightstone", 3848: "Big Bronze Knife", 2838: "Heavy Stone", 2841: "Bronze Bar", 2880: "Weak Flux",
                 2840: "Copper Bar", 3576: "Tin Bar", 2770: "Copper Ore", 2771: "Tin Ore"}.items():
        ns.data.names[i] = n
    # 10 Heavy Stone (8 in the bags, 2 in the bank), 60 Weak Flux to buy, Bronze Bar from ore
    L.execute("""MOCK.counts[2838] = 8; MOCK.bankcounts[2838] = 2; MOCK.money = 10000000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('crafting')""")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()
            if not (r.lead or r.tabs)]
    titles = [r.get("title") or r.get("header") for r in rows]
    assert titles[1] == "Next: 112 to 125"
    steps = [r for r in rows if (r.get("title") or "")[:1].isdigit()]
    # 2026-11-14: "put the buy and gather from bank steps first": buy, bank, smelt, then craft, then post
    assert [r["title"] for r in steps] == ["1. Buy on the AH", "2. Buy from a trade supplies vendor", "3. Take from the bank", "4. Smelt",
                                           "5. Make Heavy Weightstone x28", "6. Make Big Bronze Knife x15", "7. Post them on the AH"]
    assert steps[0]["sub"] == "Heavy Stone x18, Copper Ore x45, Tin Ore x45"
    assert steps[1]["sub"] == "Weak Flux x60"
    assert steps[2]["sub"] == "Heavy Stone x2"
    assert steps[3]["sub"] == "Copper Bar x45, then Tin Bar x45, then Bronze Bar x90"
    assert steps[5]["sub"].startswith("Learn it (6s 00c) · 115 to 125")
    assert steps[6]["sub"] == "AH: Heavy Weightstone x28, Big Bronze Knife x10 · vendor: Big Bronze Knife x5"
    assert "The whole climb" in titles
    # skilled up past the first craft (the game says 116): it drops off and the knives scale down
    L.execute("GetProfessions = function() return 1, nil end; GetProfessionInfo = function() return 'Blacksmithing', 0, 116, 150 end")
    L.execute("SlashCmdList.GOLDFANG('crafting')")
    rows = [dict(r) for r in L.execute("return GoldfangCurrentItems()").values()]
    steps = [strip(r["title"]) for r in rows if (r.get("title") or "")[:1].isdigit()]
    assert "4. Make Big Bronze Knife x14" in steps and not [t for t in steps if "Weightstone" in t or "bank" in t]


def test_vendor_panel_buys_the_vendor_mats_your_crafting_needs():
    # 2026-11-14: "can we have the vendor item click to buy what's needed if opened on the right vendor?"
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP + "\nGetMerchantItemMaxStack = function(i) return 20 end\n")
    ns.data.names[2880] = "Weak Flux"
    L.execute("""MOCK.counts[2838] = 28; MOCK.money = 100000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      MOCK.merchant = { { id = 2880, price = 90, stack = 1, available = -1 } }
      MOCK.fire('PLAYER_INTERACTION_MANAGER_FRAME_SHOW', 5)""")
    label = lambda: strip(L.execute("return GoldfangVendorFrame.actionText"))
    assert label() == "Buy Weak Flux x20 for 18s 00c (for Blacksmithing)"     # 60 needed: a stack per click
    ns.VendorClick()
    assert list(L.globals().MOCK.calls.values())[-1] == "buymerchant 1 20"
    L.execute("MOCK.counts[2880] = 50; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert label() == "Buy Weak Flux x10 for 9s 00c (for Blacksmithing)"
    L.execute("MOCK.counts[2880] = 60; MOCK.fire('BAG_UPDATE_DELAYED')")
    assert "Weak Flux" not in label()


def test_the_checklist_fits_your_gold_and_shows_the_rest_as_blocked():
    # 2026-11-14: "suggests to spend 7 gold, I have 1g 67s" -> "fit it to my gold, but leave a piece there ... so I know
    # the next steps are blocked as I need more gold"
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    for i, n in {3241: "Heavy Weightstone", 3848: "Big Bronze Knife", 2838: "Heavy Stone"}.items():
        ns.data.names[i] = n
    # 28 Heavy Stone in the bags: the weightstones are free; 50s spare (60s less the 10s reserve)
    L.execute("""MOCK.counts[2838] = 28; MOCK.money = 6000
      MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN'); SlashCmdList.GOLDFANG('crafting')""")
    rows = [{k: (strip(v) if isinstance(v, str) else v) for k, v in dict(r).items()} for r in L.execute("return GoldfangCurrentItems()").values()]
    steps = [r["title"] for r in rows if (r.get("title") or "")[:1].isdigit()]
    assert any(t.endswith("Make Heavy Weightstone x28") for t in steps)
    knives = [t for t in steps if "Knife" in t]
    assert len(knives) == 1 and not knives[0].endswith("x15")           # only as many as 50s buys
    head = next(r for r in rows if r.get("header") == "Then, with more gold")
    assert head["note"].endswith("more than your 50s 00c spare")
    blocked = [r for r in rows if r.get("pill") == "needs gold"]
    n_now = int(knives[0].rsplit("x", 1)[1])
    assert len(blocked) == 1 and blocked[0]["title"] == f"Make Big Bronze Knife x{15 - n_now}" and blocked[0]["dim"]
    nx = ns.ProfNext("Tarn Ember", "Blacksmithing", ns.data.plan.profPlans["Tarn Ember"]["Blacksmithing"])
    assert nx.cost <= 5000


def test_the_addons_own_errors_show_on_today_and_others_are_left_alone():
    # 2026-11-14: see a Goldfang error in the game (and the pipeline log) without a screenshot
    L, ns = boot()
    msg = "Interface/AddOns/Goldfang/Plan.lua:1814: attempt to index a nil value"
    ns.NoteError(msg)
    ns.NoteError(msg)
    ns.NoteError("Interface/AddOns/SomeoneElse/x.lua:3: oops")          # not ours
    errs = list(ns.RecentErrors().values())
    assert len(errs) == 1 and errs[0]["m"] == "Plan.lua:1814: attempt to index a nil value" and errs[0]["n"] == 2
    # (2026-11-25, the trimmed Today: one line, never the raw error text, until you click it)
    rows = [dict(d) for d in L.execute("SlashCmdList.GOLDFANG('today'); return GoldfangCurrentItems()").values()]
    assert not any("Plan.lua" in strip(d.get("text") or "") + strip(d.get("title") or "") for d in rows)
    line = next(d for d in rows if (d.get("title") or "").endswith("· click for details"))
    assert line["title"] == "1 Goldfang problem · click for details" and "Plan.lua:1814" in line["tip"]
    line["onClick"](line)
    assert any(r.startswith("Goldfang error (x2): Plan.lua:1814") for r in today(L))   # unfolded
    assert L.eval("GoldfangDB.settings.todayProblemsOpen") is True


def test_the_addons_own_errors_show_with_a_companion_problem_and_without_the_companion():
    # 2026-11-22: a companion problem returned before Goldfang's own errors, and Today without the companion had none
    status = W.render_status_lua(["addon: FAILED (ValueError: x)"], at=1794500000 - 600)
    L, ns = boot(status)
    ns.NoteError("Interface/AddOns/Goldfang/Plan.lua:1814: attempt to index a nil value")
    rows = today(L)
    assert any(r.startswith("Companion problem") for r in rows)          # (it says why the gold plan's numbers are old)
    assert not any("Plan.lua" in r for r in rows) and problems(L) == ["1 Goldfang problem · click for details"]
    L.execute("GoldfangDB.settings.todayProblemsOpen = true")
    assert any(r.startswith("Goldfang error: Plan.lua:1814") for r in today(L))
    L, ns = load_addon(None)
    L.execute("MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')")
    ns.NoteError("Interface/AddOns/Goldfang/Guide.lua:12: boom")
    assert problems(L) == ["1 Goldfang problem · click for details"] and not any("Guide.lua" in r for r in today(L))
    L.execute("GoldfangDB.settings.todayProblemsOpen = true")
    assert any(r.startswith("Goldfang error: Guide.lua:12") for r in today(L))


def test_pipeline_logs_the_addons_recent_errors(con, tmp_path):  # noqa: F811
    import time
    from wowgold import ingest
    f = tmp_path / "Goldfang.lua"
    f.write_text('GoldfangDB = { ["errors"] = { { ["t"] = %d, ["m"] = "Plan.lua:1: boom", ["n"] = 3 } } }' % int(time.time()),
                 encoding="utf-8")
    st = ingest.ingest_ledgerwright(con, f)
    assert st["addon_errors_24h"] == 1 and st["addon_error_latest"] == "Plan.lua:1: boom"


def test_a_recipe_learned_since_the_pipeline_ran_drops_its_learn_fee():
    # 2026-11-14: "Learn it (6s 00c)" stayed until a reload after learning Big Bronze Knife
    L, ns = load_addon(DATA.replace("plan = {", NEXT, 1), setup=SETUP)
    ns.data.names[3848] = "Big Bronze Knife"
    L.execute("""MOCK.money = 10000000; MOCK.fire('ADDON_LOADED', 'Goldfang'); MOCK.fire('PLAYER_LOGIN')
      SlashCmdList.GOLDFANG('crafting')""")
    knife = lambda: next(strip(r["sub"]) for r in L.execute("return GoldfangCurrentItems()").values()
                         if (r["title"] or "").endswith("Make Big Bronze Knife x15"))
    assert knife().startswith("Learn it (6s 00c)")
    L.execute("""C_TradeSkillUI = { GetAllRecipeIDs = function() return { 7408, 3116 } end,
      GetRecipeInfo = function(id) return { learned = true } end }
      MOCK.fire('TRADE_SKILL_SHOW')""")
    assert not knife().startswith("Learn it")


def test_gf_check_tells_an_earlier_error_from_one_this_session_and_keeps_a_whole_message():
    # (2026-12-01, the play session: "1 today: Bindings.xml" stayed red after a full restart. It was from before the
    # restart, and the message had been cut down to the file's name)
    L, ns = boot()
    line = lambda: next((c.st, c.detail) for c in ns.SelfCheck().values() if c.what == "Goldfang errors")
    assert "none today" in line()[1]
    ns.NoteError("Couldn't open Interface/AddOns/Goldfang/Bindings.xml")
    assert L.eval("GoldfangDB.errors[1].m") == "Couldn't open Goldfang/Bindings.xml"
    st, d = line()
    assert "since you logged in" in d and "x|r" in st
    L.execute("GoldfangDB.errors[1].t = time() - 3600")                        # (from before this session)
    st, d = line()
    assert d.startswith("1 earlier today (last at ") and "none since you logged in" in d and "full restart" in d
    assert "!|r" in st
    ns.NoteError("Interface/AddOns/Goldfang/Plan.lua:1814: attempt to index a nil value")
    assert L.eval("GoldfangDB.errors[2].m") == "Plan.lua:1814: attempt to index a nil value"
    st, d = line()
    assert d.startswith("1 since you logged in, 1 earlier today: Plan.lua:1814") and "full restart" not in d
